import html from "./editor.html";
import empty from "./empty.png";
import {render} from "./raster.mjs";
import {status} from "./state.mjs";

/*//////////////////////////////////////////////////////////////////////*/

export const routes = new Set(["/editor", "/banner.png", "/doodle.png", "/overlay.png", "/revision", "/save", "/clear"]);

export function page(token) {
    return new Response(html, {headers: {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
        "Set-Cookie": "banner=" + token + "; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=31536000"}});
}

export function version(state) {
    return Number(state.doodlerevision || 0);
}

export function store(object, state, bytes) {
    const revision = version(state);
    const previous = object.file("doodle");
    object.ctx.storage.transactionSync(() => {
        if (previous) object.store("doodlebackup" + revision, previous);
        object.store("doodle", bytes);
    });
    state.doodlerevision = revision + 1;
    state.cloudhash = null;
    state.cloudmode = true;
    state.overlayhash = null;
}

export async function handle(object, request, state) {
    const path = new URL(request.url).pathname;
    if (path === "/revision") return Response.json({revision: version(state)}, {headers: {"Cache-Control": "no-store"}});
    if (path === "/save" || path === "/clear") {
        const expected = request.headers.get("If-Match")?.replaceAll("\"", "");
        if (expected === undefined || expected !== String(version(state))) {
            return Response.json({error: "Drawing changed. Refresh before saving"}, {status: 409});
        }
        let bytes = empty;
        if (path === "/save") {
            const body = await request.text();
            if (body.length > 1400000) return new Response("drawing too large", {status: 413});
            try {
                bytes = Uint8Array.from(atob(body.includes(",") ? body.split(",")[1] : body), char => char.charCodeAt(0));
                const signature = bytes.subarray(0, 8).join(",");
                const dimensions = new DataView(bytes.buffer);
                if (signature !== "137,80,78,71,13,10,26,10" || dimensions.getUint32(16) !== 900 || dimensions.getUint32(20) !== 300) {
                    throw new Error("invalid png");
                }
            } catch {
                return new Response("invalid drawing", {status: 400});
            }
        }
        store(object, state, bytes);
        if (state.hasmodel) {
            const model = JSON.parse(new TextDecoder().decode(object.file("model")));
            model.doodle = true;
            object.store("model", new TextEncoder().encode(JSON.stringify(model)));
        }
        await object.ctx.storage.put("state", state);
        await object.publish(state);
        return object.response(state);
    }
    let bytes;
    if (path === "/overlay.png") {
        const identity = (state.cloudhash || state.bannerhash) + ":" + status(state);
        if (state.overlayhash !== identity && state.hasmodel) {
            const model = JSON.parse(new TextDecoder().decode(object.file("model")));
            bytes = await render(model, status(state), name => object.file(name), url => object.asset(url), "overlays");
            object.store("overlays", bytes);
            state.overlayhash = identity;
            await object.ctx.storage.put("state", state);
        } else bytes = object.file("overlays");
    } else bytes = object.file(path === "/banner.png" ? "base" : "doodle");
    return new Response(bytes || empty, {headers: {"Content-Type": "image/png", "Cache-Control": "no-store", "ETag": "\"" + version(state) + "\""}});
}
