import {base64} from "./oauth.mjs";

/*//////////////////////////////////////////////////////////////////////*/

const segmenter = new Intl.Segmenter("en", {granularity: "grapheme"});
const emoji = /\p{Extended_Pictographic}|\p{Regional_Indicator}/u;

export function escape(value) {
    return String(value).replace(/[&<>"']/g, char => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&apos;"}[char]));
}

function plain(value) {
    return String(value || "").replace(/<[^>]*>/g, "");
}

function parts(value) {
    return Array.from(segmenter.segment(plain(value)), entry => entry.segment);
}

export function measure(value, size, fonts) {
    return parts(value).reduce((width, part) => width + (emoji.test(part) ? size :
        Array.from(part).reduce((sum, char) => sum + (fonts.map(font => font.widths[char.codePointAt(0)])
            .find(value => value !== undefined) ?? 0.6) * size, 0)), 0);
}

export function truncate(value, size, limit, fonts) {
    value = plain(value);
    if (measure(value, size, fonts) <= limit) return value;
    let result = "";
    for (const part of parts(value)) {
        if (measure(result + part + "...", size, fonts) > limit) break;
        result += part;
    }
    return result + "...";
}

export function wrap(value, size, limit, fonts) {
    const rows = [];
    for (const paragraph of plain(value).split("\n")) {
        let current = "";
        for (const word of paragraph.split(/\s+/)) {
            const next = current + (current ? " " : "") + word;
            if (current && measure(next, size, fonts) > limit) {
                rows.push(current);
                current = truncate(word, size, limit, fonts);
            } else current = truncate(next, size, limit, fonts);
        }
        rows.push(current);
    }
    return rows;
}

export async function drawing(model, name, file, asset, now = Date.now(), layer = "all") {
    const output = [];
    const fonts = model.fonts;
    const family = escape(fonts.map(font => font.family).join(","));
    const images = {};
    const textvalues = [model.header, model.status, model.small, ...model.followers.flatMap(user => [user.name, user.handle])];
    for (const part of new Set(textvalues.flatMap(parts).filter(part => emoji.test(part)))) {
        const code = Array.from(part).map(char => char.codePointAt(0)).filter(code => code !== 0xfe0f)
            .map(code => code.toString(16)).join("-");
        try {
            images[part] = await asset("https://raw.githubusercontent.com/jdecked/twemoji/main/assets/72x72/" + code + ".png");
        } catch {}
    }
    const image = (bytes, x, y, width, height, extra = "") => {
        const uri = typeof bytes === "string" ? bytes : "data:image/png;base64," + base64(new Uint8Array(bytes));
        output.push(`<image x="${x}" y="${y}" width="${width}" height="${height}" href="${escape(uri)}" ${extra}/>`);
    };
    const text = (value, x, y, size = 15, fill = "#ffffff") => {
        let buffer = "";
        let left = x;
        const flush = () => {
            if (buffer) output.push(`<text x="${left}" y="${y}" font-family="${family}" font-size="${size}" fill="${fill}">${escape(buffer)}</text>`);
            left += measure(buffer, size, fonts);
            buffer = "";
        };
        for (const part of parts(value)) {
            if (images[part]) {
                flush();
                image(images[part], left, y - size + 3, size, size);
                left += size;
            } else buffer += part;
        }
        flush();
    };
    const box = (x, y, width, height) => output.push(`<rect x="${x - 6}" y="${y - 6}" width="${width + 12}" height="${height + 12}" rx="9" fill="#000000" fill-opacity="0.314"/>`);
    if (layer !== "overlays") {
        image(file("base"), 0, 0, 900, 300);
        if (model.doodle && file("doodle")) image(file("doodle"), 0, 0, 900, 300);
    }
    if (model.followersenabled && model.followers.length) {
        const users = model.followers.map(user => ({...user,
            name: truncate(user.name, 15, 126, fonts), handle: truncate(user.handle, 9, 108, fonts)}));
        const widths = users.map(user => 21 + measure(user.name, 15, fonts) + 5 + measure(user.handle, 9, fonts));
        const width = Math.max(measure(model.header, 15, fonts), ...widths);
        const height = 18 + users.length * 17;
        box(36, 36, width, height);
        text(model.header, 36, 48);
        for (const [index, user] of users.entries()) {
            const top = 56 + index * 17;
            output.push(`<clipPath id="avatar${index}"><circle cx="44" cy="${top + 8}" r="8"/></clipPath>`);
            if (user.image) image(user.image, 36, top, 16, 16, `clip-path="url(#avatar${index})"`);
            else output.push(`<circle cx="44" cy="${top + 8}" r="8" fill="#787878"/>`);
            text(user.name, 57, top + 12);
            text(user.handle, 62 + measure(user.name, 15, fonts), top + 12, 9, "#e0e0e0");
        }
    }
    if (model.statusenabled && model.status) {
        const rows = wrap(model.status, 15, 300, fonts).slice(0, 6);
        const small = wrap(model.small, 9, 300, fonts).slice(0, 2);
        const width = Math.max(...rows.map(row => measure(row, 15, fonts)), ...small.map(row => measure(row, 9, fonts)));
        const height = rows.length * 18 + small.length * 12;
        box(864 - width, 36, width, height);
        rows.forEach((row, index) => text(row, 864 - measure(row, 15, fonts), 48 + index * 18));
        small.forEach((row, index) => text(row, 864 - measure(row, 9, fonts), 48 + rows.length * 18 + index * 12, 9, "#e0e0e0"));
    }
    const names = model.projects.filter(project => project.expires > now).map(project => project.name);
    if (names.length) {
        const headings = ["currently", "working on"];
        const rows = names.map(name => truncate("@" + (name.includes("/") ? name : "sogful/" + name).replace(/^@/, ""), 9, 252, fonts));
        const titlewidth = 41 + Math.max(...headings.map(row => measure(row, 15, fonts)));
        const width = Math.max(titlewidth, ...rows.map(row => measure(row, 9, fonts)));
        const left = 864 - width;
        const top = 264 - 36 - rows.length * 12;
        box(left, top, width, 36 + rows.length * 12);
        image(file("sprite"), left, top, 33, 33, "image-rendering=\"optimizeSpeed\"");
        headings.forEach((heading, index) => text(heading, left + 41, top + 13 + index * 17));
        rows.forEach((row, index) => text(row, left, top + 46 + index * 12, 9, "#e0e0e0"));
    }
    const label = name === "pc" ? "online (pc)" : name === "mobile" ? "online (mobile)" : "offline";
    const width = measure(label, 15, fonts);
    box(450 - width / 2, 252, width, 18);
    text(label, 450 - width / 2, 265, 15, "#ffffff");
    return `<svg xmlns="http://www.w3.org/2000/svg" width="900" height="300">${output.join("")}</svg>`;
}
