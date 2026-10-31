import {Resvg as rasterizer, initWasm as initialize} from "@resvg/resvg-wasm";
import wasm from "./node_modules/@resvg/resvg-wasm/index_bg.wasm";
import {drawing} from "./drawing.mjs";

/*//////////////////////////////////////////////////////////////////////*/

let ready;

export async function render(model, name, file, asset, layer = "all") {
    ready ||= initialize(wasm);
    await ready;
    const svg = await drawing(model, name, file, asset, Date.now(), layer);
    const fonts = model.fonts.map((_, index) => new Uint8Array(file("font" + index)));
    const renderer = new rasterizer(svg, {font: {fontBuffers: fonts,
        defaultFontFamily: model.fonts[0].family}, imageRendering: 0});
    let image;
    try {
        image = renderer.render();
        return image.asPng().slice();
    } finally {
        if (image) image.free();
        renderer.free();
    }
}
