function encode(value) {
    return encodeURIComponent(value).replace(/[!'()*]/g, char =>
        "%" + char.charCodeAt(0).toString(16).toUpperCase());
}

export function base64(bytes) {
    let value = "";
    for (let offset = 0; offset < bytes.length; offset += 8192) {
        value += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
    }
    return btoa(value);
}

export async function authorization(url, parameters, env, nonce = crypto.randomUUID(), now = Date.now()) {
    const oauth = {
        oauth_consumer_key: env.TWITTER_CONSUMER_KEY,
        oauth_nonce: nonce,
        oauth_signature_method: "HMAC-SHA1",
        oauth_timestamp: String(Math.floor(now / 1000)),
        oauth_token: env.TWITTER_ACCESS_TOKEN,
        oauth_version: "1.0"
    };
    const entries = Object.entries({...parameters, ...oauth})
        .map(([key, value]) => [encode(key), encode(value)])
        .sort(([leftkey, leftvalue], [rightkey, rightvalue]) =>
            leftkey < rightkey ? -1 : leftkey > rightkey ? 1 :
                leftvalue < rightvalue ? -1 : leftvalue > rightvalue ? 1 : 0);
    const normalized = entries.map(pair => pair.join("=")).join("&");
    const input = "POST&" + encode(url) + "&" + encode(normalized);
    const encoder = new TextEncoder();
    const key = await crypto.subtle.importKey("raw", encoder.encode(
        encode(env.TWITTER_CONSUMER_SECRET) + "&" + encode(env.TWITTER_ACCESS_TOKEN_SECRET)),
        {name: "HMAC", hash: "SHA-1"}, false, ["sign"]);
    oauth.oauth_signature = base64(new Uint8Array(await crypto.subtle.sign("HMAC", key, encoder.encode(input))));
    return "OAuth " + Object.entries(oauth).map(([key, value]) => encode(key) + "=\"" + encode(value) + "\"").join(", ");
}

export async function upload(bytes, env) {
    const url = "https://api.x.com/1.1/account/update_profile_banner.json";
    const parameters = {banner: base64(new Uint8Array(bytes))};
    const response = await fetch(url, {
        method: "POST",
        headers: {"Authorization": await authorization(url, parameters, env),
            "Content-Type": "application/x-www-form-urlencoded"},
        body: new URLSearchParams(parameters),
        signal: AbortSignal.timeout(20000)
    });
    if (!response.ok) {
        const error = new Error("profile banner upload failed: " + response.status + " " + (await response.text()).slice(0, 400));
        error.status = response.status;
        const reset = Number(response.headers.get("x-rate-limit-reset")) * 1000;
        const wait = Number(response.headers.get("retry-after")) * 1000;
        error.retryat = Math.max(Date.now() + (response.status === 400 ? 900000 : 120000), reset || 0, Date.now() + (wait || 0));
        throw error;
    }
    await response.arrayBuffer();
}
