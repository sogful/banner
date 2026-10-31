import {DurableObject as durableobject} from "cloudflare:workers";
import {status, deadline} from "./state.mjs";
import {upload, base64} from "./oauth.mjs";
import {refresh} from "./feeds.mjs";
import {render} from "./raster.mjs";
import {routes, page, handle as editor, store as storedoodle, version} from "./editor.mjs";

/*//////////////////////////////////////////////////////////////////////*/

export class presence extends durableobject {
    constructor(ctx, env) {
        super(ctx, env);
        this.pending = Promise.resolve();
        this.sql = ctx.storage.sql;
        this.sql.exec("CREATE TABLE IF NOT EXISTS files (name TEXT PRIMARY KEY, content BLOB NOT NULL)");
        this.sql.exec("CREATE TABLE IF NOT EXISTS cache (name TEXT PRIMARY KEY, content BLOB NOT NULL, type TEXT, seen INTEGER)");
    }

    serial(action) {
        const result = this.pending.then(action);
        this.pending = result.catch(() => {});
        return result;
    }

    async fetch(request) {
        return this.serial(() => this.handle(request));
    }

    async alarm() {
        return this.serial(async () => {
            const state = await this.ctx.storage.get("state") || {};
            await this.publish(state);
        });
    }

    file(name) {
        return this.sql.exec("SELECT content FROM files WHERE name = ?", name).toArray()[0]?.content;
    }

    store(name, bytes) {
        this.sql.exec("INSERT OR REPLACE INTO files (name, content) VALUES (?, ?)", name,
            bytes instanceof Uint8Array ? bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) : bytes);
    }

    async asset(url) {
        const host = new URL(url).hostname;
        if (!["pbs.twimg.com", "raw.githubusercontent.com"].includes(host)) throw new Error("unsupported image host");
        const cached = this.sql.exec("SELECT content, type, seen FROM cache WHERE name = ?", url).toArray()[0];
        if (cached && Date.now() - cached.seen < 86400000) {
            return "data:" + cached.type + ";base64," + base64(new Uint8Array(cached.content));
        }
        const response = await fetch(url, {signal: AbortSignal.timeout(10000)});
        if (!response.ok) throw new Error("image fetch failed: " + response.status);
        const type = response.headers.get("Content-Type")?.split(";")[0];
        if (!["image/png", "image/jpeg", "image/webp", "image/gif"].includes(type)) throw new Error("unsupported image type");
        const bytes = await response.arrayBuffer();
        if (bytes.byteLength > 1000000) throw new Error("image too large");
        this.sql.exec("INSERT OR REPLACE INTO cache (name, content, type, seen) VALUES (?, ?, ?, ?)", url, bytes, type, Date.now());
        this.sql.exec("DELETE FROM cache WHERE seen < ?", Date.now() - 604800000);
        return "data:" + type + ";base64," + base64(new Uint8Array(bytes));
    }

    async handle(request) {
        const path = new URL(request.url).pathname;
        const state = await this.ctx.storage.get("state") || {};
        if (routes.has(path)) return editor(this, request, state);
        if (path === "/state") return this.response(state);
        if (path === "/preview") {
            const name = new URL(request.url).searchParams.get("status") || status(state);
            if (!["pc", "mobile", "offline"].includes(name)) return new Response("invalid status", {status: 400});
            const bytes = this.file(name);
            return new Response(bytes || "not ready", {status: bytes ? 200 : 404,
                headers: {"Content-Type": bytes ? "image/png" : "text/plain", "Cache-Control": "no-store"}});
        }
        if (path === "/pc" || path === "/sync") {
            const multipart = request.headers.get("Content-Type")?.startsWith("multipart/form-data");
            const data = multipart ? await request.formData() : await request.json();
            const value = key => multipart ? data.get(key) : data[key];
            if (path === "/sync") {
                const conflict = Number(value("doodlerevision") || 0) !== version(state);
                const files = [];
                if (multipart) {
                    for (const [name, blob] of data) {
                        if (!(blob instanceof File)) continue;
                        if (!/^(pc|mobile|offline|base|doodle|sprite|font[01])$/.test(name) || blob.size > 2000000) {
                            return new Response("invalid image", {status: 400});
                        }
                        const bytes = await blob.arrayBuffer();
                        if (name === "doodle" && conflict) continue;
                        const signature = new Uint8Array(bytes, 0, Math.min(8, bytes.byteLength));
                        if (!name.startsWith("font") && signature.join(",") !== "137,80,78,71,13,10,26,10") return new Response("invalid png", {status: 400});
                        files.push([name, bytes]);
                    }
                    this.ctx.storage.transactionSync(() => {
                        for (const [name, bytes] of files) {
                            if (name === "doodle") continue;
                            this.sql.exec("INSERT OR REPLACE INTO files (name, content) VALUES (?, ?)", name, bytes);
                        }
                    });
                    const doodle = files.find(([name]) => name === "doodle");
                    if (doodle && base64(new Uint8Array(this.file("doodle") || [])) !== base64(new Uint8Array(doodle[1]))) {
                        storedoodle(this, state, doodle[1]);
                    }
                }
                if (value("bannerhash")) state.bannerhash = value("bannerhash");
                if (value("model")) {
                    const model = JSON.parse(value("model"));
                    if (conflict) model.doodle = true;
                    this.store("model", new TextEncoder().encode(JSON.stringify(model)));
                    state.hasmodel = true;
                    state.cloudhash = null;
                    state.overlayhash = null;
                    state.nextfeed = Date.now() + 300000;
                }
                state.cloudmode = conflict;
                state.doodlestale = conflict;
            }
            state.pcseen = Date.now();
            state.pconline = value("online") === true || value("online") === "true";
            const manual = value("manual");
            state.manual = manual === true || manual === "true" ? true : manual === false || manual === "false" ? false : null;
        } else if (path === "/mobile") {
            const data = await request.json();
            state.mobileseen = Date.now();
            state.mobileconnected = data.connected !== false;
            if (data.active === true) state.mobilelast = Date.now();
            else if (Number.isFinite(data.lastactive) && data.lastactive > 0) {
                state.mobilelast = Math.max(state.mobilelast || 0, Math.min(Date.now(), data.lastactive));
            }
        } else if (path === "/refresh") {
            state.nextfeed = 0;
        } else if (path !== "/tick") {
            return new Response("not found", {status: 404});
        }
        await this.publish(state);
        return this.response(state);
    }

    response(state) {
        return Response.json({status: status(state), pcseen: state.pcseen || 0,
            mobilelast: state.mobilelast || 0, published: state.published || null,
            mobileseen: state.mobileseen || 0, mobileconnected: state.mobileconnected !== false,
            lastbanner: state.lastbanner || 0, retryat: state.retryat || null,
            revision: version(state), doodlestale: Boolean(state.doodlestale),
            feedupdated: state.feedupdated || 0, feederror: state.feederror || null,
            error: state.error || null}, {headers: {"Cache-Control": "no-store"}});
    }

    async publish(state) {
        const now = Date.now();
        if (!state.retryat || now >= state.retryat) {
            state.retryat = null;
            try {
                const name = status(state, now);
                if (state.hasmodel && (name !== "pc" || state.cloudmode)) {
                    const model = JSON.parse(new TextDecoder().decode(this.file("model")));
                    if (name !== "pc" && (!state.nextfeed || now >= state.nextfeed)) {
                        state.feederror = await refresh(model, url => this.asset(url));
                        state.feedupdated = Date.now();
                        state.nextfeed = Date.now() + 300000;
                        state.cloudhash = null;
                        this.store("model", new TextEncoder().encode(JSON.stringify(model)));
                    }
                    if (!state.cloudhash || state.cloudstatus !== name) {
                        const bytes = await render(model, name, key => this.file(key), url => this.asset(url));
                        this.store(name, bytes);
                        state.cloudhash = base64(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)));
                        state.cloudstatus = name;
                    }
                }
                if (name === "pc") state.nextfeed = null;
                const identity = ((name !== "pc" || state.cloudmode) && state.cloudhash || state.bannerhash) + ":" + name;
                const bytes = this.file(name);
                if (bytes && state.published !== identity) {
                    if (now - (state.lastbanner || 0) < 45000) {
                        state.retryat = state.lastbanner + 45000;
                    } else {
                        await upload(bytes, this.env);
                        state.published = identity;
                        state.lastbanner = Date.now();
                    }
                }
                state.error = null;
            } catch (error) {
                state.error = String(error.message);
                state.retryat = error.retryat || Date.now() + 120000;
                console.error(state.error);
            }
        }
        await this.ctx.storage.put("state", state);
        const next = deadline(state);
        if (next) await this.ctx.storage.setAlarm(next);
        else await this.ctx.storage.deleteAlarm();
    }
}

/*//////////////////////////////////////////////////////////////////////*/

export default {
    async fetch(request, env) {
        const path = new URL(request.url).pathname;
        if (path === "/favicon.ico") return new Response(null, {status: 204});
        const cookie = routes.has(path) ? request.headers.get("Cookie")?.match(/(?:^|;\s*)banner=([^;]+)/)?.[1] : null;
        const token = request.headers.get("Authorization") || (cookie ? "Bearer " + cookie : null);
        const pc = Boolean(env.BANNER_PC_TOKEN) && token === "Bearer " + env.BANNER_PC_TOKEN;
        const mobile = Boolean(env.BANNER_MOBILE_TOKEN) && token === "Bearer " + env.BANNER_MOBILE_TOKEN;
        if (!pc && !mobile) return new Response("unauthorized", {status: 401});
        if (mobile && !["/mobile", "/state"].includes(path) && !routes.has(path)) return new Response("forbidden", {status: 403});
        const read = ["/state", "/preview", "/editor", "/banner.png", "/doodle.png", "/overlay.png", "/revision"].includes(path);
        if ((read ? "GET" : "POST") !== request.method) {
            return new Response("method not allowed", {status: 405});
        }
        if (path === "/editor") return page(token.slice(7));
        const origin = request.headers.get("Origin");
        if (!read && cookie && origin && origin !== new URL(request.url).origin) return new Response("forbidden", {status: 403});
        if (Number(request.headers.get("Content-Length")) > 8000000) return new Response("request too large", {status: 413});
        return env.presence.get(env.presence.idFromName("banner")).fetch(request);
    },
    async scheduled(controller, env, ctx) {
        ctx.waitUntil(env.presence.get(env.presence.idFromName("banner"))
            .fetch(new Request("https://internal/tick", {method: "POST"})));
    }
};
