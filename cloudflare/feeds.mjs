import {base64} from "./oauth.mjs";

/*//////////////////////////////////////////////////////////////////////*/

export async function transaction(seed, path, now = Date.now(), random = crypto.getRandomValues(new Uint8Array(1))[0]) {
    if (!seed) return "0".repeat(94);
    const stamp = Math.floor(now / 1000) - 1682924400;
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256",
        new TextEncoder().encode("GET!" + path + "!" + stamp + seed.keyword + seed.animation)));
    const key = Uint8Array.from(atob(seed.key), character => character.charCodeAt(0));
    const bytes = [...key, ...Array.from({length: 4}, (_, index) => (stamp >>> (index * 8)) & 255),
        ...digest.subarray(0, 16), seed.number];
    return base64(new Uint8Array([random, ...bytes.map(byte => byte ^ random)])).replace(/=+$/, "");
}

function users(node, result = []) {
    if (Array.isArray(node)) {
        for (const value of node) users(value, result);
    } else if (node && typeof node === "object") {
        const user = node.user_results?.result;
        if (user) {
            const core = user.core || {};
            const legacy = user.legacy || {};
            const handle = core.screen_name || legacy.screen_name;
            if (handle && !result.some(entry => entry.handle === "@" + handle)) {
                result.push({name: core.name || legacy.name || handle, handle: "@" + handle,
                    url: user.avatar?.image_url || legacy.profile_image_url_https || ""});
            }
        }
        for (const value of Object.values(node)) users(value, result);
    }
    return result;
}

async function followers(source, fallback = false) {
    const operation = fallback ? "BlueVerifiedFollowers" : source.operation;
    const qid = fallback ? "94iKIFXsW369GcGrPaEBcA" : source.qid;
    const path = "/i/api/graphql/" + qid + "/" + operation;
    const query = new URLSearchParams({variables: JSON.stringify({userId: source.user,
        count: Math.max(20, source.count), includePromotedContent: false, ...(fallback ? {} : source.variables)}),
        features: JSON.stringify(source.features)});
    const response = await fetch("https://x.com" + path + "?" + query, {
        headers: {"Authorization": "Bearer " + source.bearer, "x-csrf-token": source.ctzero,
            "x-twitter-active-user": "yes", "x-twitter-auth-type": "OAuth2Session",
            "x-twitter-client-language": "en", "x-client-transaction-id": await transaction(source.seed, path),
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
            "Referer": "https://x.com/", "Cookie": "auth_token=" + source.auth + "; ct0=" + source.ctzero,
            "Content-Type": "application/json"},
        signal: AbortSignal.timeout(15000)
    });
    if (!response.ok) {
        await response.arrayBuffer();
        if (!fallback && operation === "Followers") return followers(source, true);
        throw new Error("followers fetch failed: " + response.status);
    }
    const data = await response.json();
    const result = users(data).slice(0, source.count);
    if (!result.length) throw new Error("followers response contained no users");
    return result;
}

function decode(text) {
    return text.replace(/&(#x[0-9a-f]+|#\d+|amp|lt|gt|quot|apos);/gi, (match, entity) => {
        if (entity.startsWith("#")) {
            const code = entity[1].toLowerCase() === "x" ? parseInt(entity.slice(2), 16) : Number(entity.slice(1));
            return code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : "";
        }
        return {amp: "&", lt: "<", gt: ">", quot: "\"", apos: "'"}[entity.toLowerCase()] || match;
    });
}

export async function refresh(model, asset) {
    const errors = [];
    if (model.statusenabled) {
        try {
            const response = await fetch("https://status.cafe/users/" + encodeURIComponent(model.statususer) + "/status.json",
                {signal: AbortSignal.timeout(10000)});
            if (!response.ok) throw new Error("status.cafe fetch failed: " + response.status);
            const data = await response.json();
            model.status = decode(data.content || "N/A");
            model.small = (data.timeAgo || "") + " (from status.cafe/" + model.statususer + ")";
        } catch (error) {
            errors.push(error.message);
        }
    }
    if (model.followersenabled && model.source.auth && model.source.ctzero) {
        try {
            const result = await followers(model.source);
            for (const user of result) {
                try {
                    user.image = user.url ? await asset(user.url) : "";
                } catch {
                    user.image = model.followers.find(previous => previous.handle === user.handle)?.image || "";
                }
            }
            model.followers = result;
        } catch (error) {
            errors.push(error.message);
        }
    }
    return errors.join("; ") || null;
}
