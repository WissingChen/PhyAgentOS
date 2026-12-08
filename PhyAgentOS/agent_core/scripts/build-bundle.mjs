/** Build the self-contained worker artifact and its bundled license notices. */

import {
	existsSync,
	readdirSync,
	readFileSync,
	statSync,
	writeFileSync,
} from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const packageRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");

const result = await build({
	absWorkingDir: packageRoot,
	entryPoints: [resolve(packageRoot, "dist/src/worker.js")],
	outfile: resolve(packageRoot, "dist/worker.mjs"),
	bundle: true,
	format: "esm",
	platform: "node",
	target: "node22",
	legalComments: "eof",
	metafile: true,
	sourcemap: false,
	banner: {
		js: 'import { createRequire as __paosCreateRequire } from "node:module"; const require = __paosCreateRequire(import.meta.url);',
	},
});

writeFileSync(
	resolve(packageRoot, "dist/THIRD_PARTY_NOTICES.txt"),
	collectNotices(result.metafile.inputs),
);

function collectNotices(inputs) {
	const packages = new Map();
	for (const input of Object.keys(inputs)) {
		const absolute = resolve(packageRoot, input);
		const root = findPackageRoot(absolute);
		if (!root || packages.has(root)) continue;
		const manifest = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
		if (typeof manifest.name === "string" && manifest.name.startsWith("@paos/")) {
			continue;
		}
		packages.set(root, {
			name: manifest.name ?? "unknown",
			version: manifest.version ?? "",
			license: licenseLabel(manifest.license),
			root,
		});
	}

	const sections = [];
	sections.push(
		"PAOS agent Core bundles the following third-party software.",
		"Each entry reproduces the license or notice shipped with the source.",
		"",
	);
	for (const entry of [...packages.values()].sort((a, b) =>
		`${a.name}@${a.version}`.localeCompare(`${b.name}@${b.version}`),
	)) {
		sections.push("=".repeat(79));
		sections.push(`${entry.name}${entry.version ? ` ${entry.version}` : ""} (${entry.license})`);
		sections.push("=".repeat(79));
		const text = readLicenseText(entry.root);
		sections.push(text ?? `License: ${entry.license}`);
		sections.push("");
	}

	// Vendored upstream source is compiled into agent_model/dist before this
	// bundle runs, so its package roots are no longer visible in the metafile.
	const vendoredSources = [
		["@earendil-works/pi-agent-core", "vendored pi Agent loop", "../agent_core/vendor/pi-agent-core"],
		["@earendil-works/pi-ai", "vendored pi model protocol", "../agent_model/vendor/pi-ai"],
		["@earendil-works/pi-schema", "vendored pi JSON Schema validator", "../agent_model/vendor/pi-schema"],
		["@earendil-works/pi-telemetry", "vendored pi telemetry contracts", "../agent_model/vendor/pi-telemetry"],
	];
	for (const [name, description, relativeRoot] of vendoredSources) {
		const root = resolve(packageRoot, relativeRoot);
		const license = readLicenseText(root);
		sections.push("=".repeat(79));
		sections.push(`${name} 1.6.0 (MIT) - ${description}`);
		sections.push("=".repeat(79));
		sections.push(license ?? "License: MIT");
		sections.push("");
	}

	const typeboxNotice = join(
		packageRoot,
		"../agent_model/vendor/pi-schema/THIRD_PARTY_NOTICES/typebox-LICENSE",
	);
	if (existsSync(typeboxNotice)) {
		sections.push("=".repeat(79));
		sections.push("TypeBox (MIT) - schema compatibility reference used by pi-schema");
		sections.push("=".repeat(79));
		sections.push(readFileSync(typeboxNotice, "utf8"));
		sections.push("");
	}

	return `${sections.join("\n").trim()}\n`;
}

function findPackageRoot(file) {
	let current = dirname(file);
	while (true) {
		if (existsSync(join(current, "package.json"))) return current;
		const parent = dirname(current);
		if (parent === current) return null;
		current = parent;
	}
}

function readLicenseText(root) {
	const names = readdirSync(root).filter((name) =>
		/^(license|licence|copying|notice)(\.|$)/i.test(name),
	);
	for (const name of names) {
		const path = join(root, name);
		try {
			if (statSync(path).isFile()) return readFileSync(path, "utf8");
		} catch {
			// Try the next candidate.
		}
	}
	return null;
}

function licenseLabel(license) {
	if (typeof license === "string") return license;
	if (license && typeof license === "object" && typeof license.type === "string") {
		return license.type;
	}
	return "see notice";
}
