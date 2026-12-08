/** Node entry point for one long-lived PAOS agent Core process. */

import { createInterface } from "node:readline";
import { createAgentCore } from "./loop.ts";
import {
	decodeIncomingMessage,
	encodeOutgoingMessage,
	type OutgoingMessage,
	PROTOCOL_VERSION,
	ProtocolError,
} from "./protocol.ts";

let shuttingDown = false;

function writeMessage(message: OutgoingMessage): Promise<void> {
	return new Promise((resolve, reject) => {
		process.stdout.write(encodeOutgoingMessage(message), (error) => {
			if (error) reject(error);
			else resolve();
		});
	});
}

function shutdown(code: number): void {
	if (shuttingDown) return;
	shuttingDown = true;
	process.exitCode = code;
	setImmediate(() => process.exit(code));
}

const core = createAgentCore({
	send: writeMessage,
});

void writeMessage({ type: "ready", protocol_version: PROTOCOL_VERSION });

const lines = createInterface({
	input: process.stdin,
	terminal: false,
});

let queue: Promise<void> = Promise.resolve();

lines.on("line", (line) => {
	if (!line.trim()) return;
	queue = queue.then(async () => {
		try {
			const message = decodeIncomingMessage(line);
			await core.handle(message);
			if (message.type === "close") {
				await core.close();
				shutdown(0);
			}
		} catch (error) {
			if (error instanceof ProtocolError) {
				await writeMessage({ type: "error", message: error.message }).catch(() => {});
				return;
			}
			await writeMessage({
				type: "error",
				message: error instanceof Error ? error.message : String(error),
			}).catch(() => {});
		}
	});
});

lines.on("close", () => {
	queue = queue.then(async () => {
		await core.close();
		shutdown(0);
	});
});

process.on("uncaughtException", (error) => {
	void writeMessage({ type: "error", message: `uncaught Core exception: ${error.message}` })
		.catch(() => {})
		.finally(() => shutdown(1));
});

process.on("unhandledRejection", (reason) => {
	void writeMessage({
		type: "error",
		message: `unhandled Core rejection: ${reason instanceof Error ? reason.message : String(reason)}`,
	})
		.catch(() => {})
		.finally(() => shutdown(1));
});
