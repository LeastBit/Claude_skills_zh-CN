// 本文件基于 Anthropic Skills 进行简体中文本地化。
// 为 pptxgenjs 编写的演示文稿设置其自身的主题颜色和主题名称。pptxgenjs 会设置主题的
// 两种字体（pres.theme），但硬编码了 Office 的调色板，因此方案颜色会解析为 Office 的调色板颜色
// 蓝色和橙色，直到演示文稿的颜色写入 ppt/theme/theme1.xml 为止。
//
//   const { applyTheme } = require("<this skill's directory>/scripts/apply_theme.js");
//   await pres.writeFile({ fileName: "deck.pptx" });
//   await applyTheme("deck.pptx", {
//     name: "Northwind",
//     colors: { dk1, lt1, dk2, lt2, accent1, accent2, accent3, accent4, accent5, accent6, hlink, folHlink },
//   });   // 额外键（headFontFace 等）会被忽略，十二种颜色也可以改放在 name 旁边
//
//   node scripts/apply_theme.js deck.pptx theme.json [out.pptx]     # 同上，在 shell 中执行
//
// 颜色为六位十六进制数字，不带“#”。除非提供第三个参数，否则演示文稿会原地重写
// 指定另一个文件。如果演示文稿中任意位置的颜色不是六位，它就会抛出错误，并且不更改任何内容
// 十六进制数字，这正是把方案颜色传入仅接受十六进制的选项时得到的结果。
//
// 作为在 pres.writeFile() 之后重写演示文稿的步骤，它还会处理 pptxgenjs 写入的两种故障
// 这些故障会让 PowerPoint 提示修复演示文稿：它会修补 <c:crossesAt val="autoZero"/>，并且它
// 当 line dash 不是虚线样式时抛出错误。
const fs = require("fs");

// jszip 随 pptxgenjs 一起提供，但并不总是安装在直接 require("jszip") 就能找到的位置。
// 因此它从 pptxgenjs 旁边加载。两者的查找方式与本文件中任何 require() 相同
// 会找到它们：从本文件所在目录逐级向上，然后是 NODE_PATH 和 Node 的全局文件夹。
// 查找不会从工作目录或调用脚本所在目录开始。
function loadJSZip() {
	try {
		return require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
	} catch {
		throw new Error(`pptxgenjs and the jszip that comes with it cannot be found from ${__filename}. If pptxgenjs is installed beside your own script, run node with NODE_PATH set to that node_modules folder. Nothing was changed.`);
	}
}

const SLOTS = ["dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"];
// 来自演示文稿的名称或值，用于模型会读取的错误信息：加引号、截断，且不留下任何未处理的不可打印字符。
const shown = (s) => JSON.stringify(String(s).slice(0, 80)).replace(/[\p{C}\u2028\u2029]/gu, (c) => "\\u{" + c.codePointAt(0).toString(16) + "}");
const DASHES = ["solid", "dot", "dash", "lgDash", "dashDot", "lgDashDot", "lgDashDotDot", "sysDash", "sysDot", "sysDashDot", "sysDashDotDot"];

function themeXml(xml, theme) {
	if (!theme || !theme.name) throw new Error("theme.name is required. Nothing was changed.");
	// 名称会写入 XML 属性：去掉控制字符，转义 &、<、> 和双引号。
	const name = String(theme.name).replace(/[\x00-\x08\x0B\x0C\x0E-\x1F]/g, "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
	const colors = theme.colors || theme; // { name, colors: {...} }, or flat { name, dk1, ... }
	for (const k of SLOTS) {
		if (!/^[0-9A-Fa-f]{6}$/.test(String(colors[k]))) throw new Error(`theme.colors.${k} is ${JSON.stringify(colors[k])}; it must be six hex digits with no "#" (slots: ${SLOTS.join(" ")}). Nothing was changed.`);
	}
	const scheme = `<a:clrScheme name="${name}">` + SLOTS.map((k) => `<a:${k}><a:srgbClr val="${String(colors[k]).toUpperCase()}"/></a:${k}>`).join("") + "</a:clrScheme>";
	// 使用函数形式替换，这样名称中的 "$" 不会被当作替换模式读取。
	// 主题、其配色方案和字体方案各自带有一个名称；任何一个都不应仍写着 Office。
	const out = xml
		.replace(/<a:clrScheme\b[\s\S]*?<\/a:clrScheme>/, () => scheme)
		.replace(/(<a:(?:theme|fontScheme)\b[^>]*?\bname=")[^"]*"/g, (_, head) => `${head}${name}"`);
	if (!out.includes(scheme)) throw new Error("ppt/theme/theme1.xml has no <a:clrScheme> to replace; this script expects the theme part pptxgenjs writes. Nothing was changed.");
	return out;
}

async function applyTheme(deckPath, theme, outPath = deckPath) {
	const zip = await loadJSZip().loadAsync(fs.readFileSync(deckPath));
	const part = "ppt/theme/theme1.xml"; // the one theme part pptxgenjs writes; the slide master and the notes master share it
	if (!zip.file(part)) throw new Error(`${deckPath} has no ${part}; this script is for decks pptxgenjs wrote. Nothing was changed.`);
	zip.file(part, themeXml(await zip.file(part).async("string"), theme));

	// 传给仅接受十六进制值的选项的方案颜色会被写成 <a:srgbClr val="bg2"/>，这
	// 并不是颜色。pptxgenjs 不会发出警告；因此在这里停止。
	for (const name of Object.keys(zip.files)) {
		if (!name.endsWith(".xml")) continue;
		const xml = await zip.file(name).async("string");
		const bad = xml.match(/<a:srgbClr val="((?![0-9A-Fa-f]{6}")[^"]*)"/);
		if (bad) throw new Error(`${shown(name)} has an <a:srgbClr> whose val is ${shown(bad[1])}, not six hex digits. Usually a scheme color was given to an option that takes hex only (valGridLine.color, catGridLine.color, shadow.color, or chartColors / invertedColors on a one-series bar chart). Pass the six-digit hex from your theme object there and rebuild. Nothing was changed.`);

		// pptxgenjs 会不加检查地直接写入虚线选项，并把数组写成 "solid,dash"。
		const dash = [...xml.matchAll(/<a:prstDash val="([^"]*)"/g)].find((m) => !DASHES.includes(m[1].trim()));
		if (dash) throw new Error(`${shown(name)} has an <a:prstDash> whose val is ${shown(dash[1])}, which is not a dash style, and PowerPoint would offer to repair the deck. Give line.dashType, a chart's lineDash (one word for the whole chart, not an array), catAxisLineStyle or valAxisLineStyle one of: ${DASHES.join(" ")}. Then rebuild. Nothing was changed.`);

		// pptxgenjs 会把 valAxisCrossesAt: 0 写成 <c:crossesAt val="autoZero"/>。<c:crossesAt> 接受
		// 一个数字；该词应放在 <c:crosses> 中，在那里含义相同：在零处交叉。
		if (xml.includes('<c:crossesAt val="autoZero"/>')) zip.file(name, xml.replaceAll('<c:crossesAt val="autoZero"/>', '<c:crosses val="autoZero"/>'));
	}
	// 文件夹的 ZIP 条目（"ppt/slides/"）不是部件，而 pptxgenjs 会为每个文件夹写一个条目。
	// 某云端协同编辑服务报告称，编辑带有这些条目的演示文稿时出现问题。它们被丢弃
	// 在此处是出于这个原因，而不是为了节省空间。（zip.remove() 会连同该文件夹中的文件一起删除。）
	for (const name of Object.keys(zip.files)) if (zip.files[name].dir) delete zip.files[name];

	fs.writeFileSync(outPath, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

module.exports = { applyTheme };

if (require.main === module) {
	const [deck, themeFile, out] = process.argv.slice(2);
	if (!deck || !themeFile) {
		console.error("用法：node apply_theme.js deck.pptx theme.json [out.pptx]");
		process.exit(2);
	}
	let theme;
	try {
		theme = JSON.parse(fs.readFileSync(themeFile, "utf8"));
	} catch (e) {
		console.error(`Error: cannot read ${themeFile} as JSON (${e.message}). Nothing was changed.`);
		process.exit(1);
	}
	applyTheme(deck, theme, out || deck).then(
		() => console.log(`Theme written to ${out || deck}`),
		(e) => { console.error(`Error: ${e.message}`); process.exit(1); }
	);
}
