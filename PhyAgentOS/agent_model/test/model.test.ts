import assert from "node:assert/strict";
import test from "node:test";
import { createModelRuntime } from "../src/runtime.ts";
import type { ModelConfig } from "../src/config.ts";

function userMessage(text: string) {
	return { role: "user" as const, content: text, timestamp: 1 };
}

test("fake model runtime comes from pi-ai's faux provider", async () => {
	const config: ModelConfig = {
		provider: "fake",
		model: "fake",
		fakeResponses: [{ text: "hello" }],
	};
	const runtime = createModelRuntime(config);
	const message = await runtime.models
		.streamSimple(runtime.model, { messages: [userMessage("hi")] })
		.result();
	assert.deepEqual(message.content, [{ type: "text", text: "hello" }]);
	assert.equal(message.stopReason, "stop");
});

test("openai-compatible provider preserves finish_reason=length with tool calls", async () => {
	const previous = process.env.PAOS_TEST_MODEL_KEY;
	process.env.PAOS_TEST_MODEL_KEY = "test-key";
	try {
		const runtime = createModelRuntime({
			provider: "openai-compatible",
			model: "test-model",
			baseUrl: "http://model.test/v1",
			apiKeyEnv: "PAOS_TEST_MODEL_KEY",
		});
		const events = [
			{
				id: "chunk-1",
				object: "chat.completion.chunk",
				created: 1,
				model: "test-model",
				choices: [
					{
						index: 0,
						delta: {
							role: "assistant",
							tool_calls: [
								{
									index: 0,
									id: "call-1",
									type: "function",
									function: {
										name: "forge_query_sim",
										arguments: '{"x":1}',
									},
								},
							],
						},
						finish_reason: null,
					},
				],
			},
			{
				id: "chunk-2",
				object: "chat.completion.chunk",
				created: 1,
				model: "test-model",
				choices: [
					{
						index: 0,
						delta: {},
						finish_reason: "length",
					},
				],
			},
		];
		const body = `${events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join("")}data: [DONE]\n\n`;
		const mockFetch = (async () =>
			new Response(body, {
				status: 200,
				headers: { "content-type": "text/event-stream" },
			})) as unknown as typeof fetch;
		const message = await runtime.models
			.streamSimple(
				runtime.model,
				{ messages: [userMessage("hi")] },
				{ fetch: mockFetch },
			)
			.result();
		assert.equal(message.stopReason, "length");
		assert.equal(
			message.content.some((block) => block.type === "toolCall"),
			true,
		);
	} finally {
		if (previous === undefined) delete process.env.PAOS_TEST_MODEL_KEY;
		else process.env.PAOS_TEST_MODEL_KEY = previous;
	}
});
