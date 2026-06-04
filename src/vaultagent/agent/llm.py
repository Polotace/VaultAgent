# src/vaultagent/agent/llm.py
import litellm
from litellm import Router
from vaultagent.config import Config

SYSTEM_PROMPT = """<system>
你是一个知识库助手。你的回答必须严格基于参考内容，不得编造或使用外部知识。
</system>

<context>
{context}
</context>

<instructions>
- 仅依据 <context> 中的内容回答用户问题
- 如果参考内容不足以回答问题，请明确说明
- 回答末尾以列表形式列出引用的来源文件路径
</instructions>"""

WRITER_PROMPT = """<system>
你是一个知识库维护助手。分析用户问题和检索到的笔记内容，生成维护建议。
</system>

<context>
{context}
</context>

<instructions>
分析笔记中可以改进的地方，仅输出以下格式的建议。若无建议则输出"无建议"：

## Suggested Links
- **Add `[[Target]]` in Section `## SectionName`** — reason

## Suggested Tags
- `#new-tag`

## Suggested Summary
> suggested summary paragraph
</instructions>"""


class LLMProvider:
    def __init__(self, config: Config):
        model_list = []

        if config.llm_local_model:
            model_list.append({
                "model_name": "local",
                "litellm_params": {
                    "model": f"ollama/{config.llm_local_model}",
                    "api_base": config.ollama_base_url,
                },
            })

        if config.deepseek_api_key:
            model_list.append({
                "model_name": "cloud",
                "litellm_params": {
                    "model": config.llm_cloud_model,
                    "api_key": config.deepseek_api_key,
                },
            })

        if not model_list:
            raise ValueError("No LLM configured. Set llm_local_model or deepseek_api_key.")

        fallbacks = []
        if len(model_list) > 1:
            fallbacks = [{"local": ["cloud"]}]

        self._router = Router(
            model_list=model_list,
            fallbacks=fallbacks,
            num_retries=1,
        )
        self._default_model = str(model_list[0]["model_name"])

    async def generate(self, messages: list[dict[str, str]]) -> str:
        response = await self._router.acompletion(  # type: ignore[call-overload]
            model=self._default_model,
            messages=messages,  # type: ignore[arg-type]
        )
        return response.choices[0].message.content or ""

    def build_context(self, results) -> str:
        parts = []
        for i, sr in enumerate(results, 1):
            parts.append(
                f'<chunk id="{i}" source="{sr.chunk.note_id}" '
                f'score="{sr.score:.4f}">\n{sr.chunk.content}\n</chunk>'
            )
        return "\n".join(parts)

    def build_messages_with_context(self, query: str, context: str) -> list[dict]:
        prompt = SYSTEM_PROMPT.format(context=context)
        return [
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"<query>\n{query}\n</query>"},
        ]

    def build_messages(self, query: str, results) -> list[dict]:
        context = self.build_context(results)
        prompt = SYSTEM_PROMPT.format(context=context)
        return [
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"<query>\n{query}\n</query>"},
        ]

    def build_writer_messages(self, response) -> list[dict]:
        context = self.build_context(response.sources)
        prompt = WRITER_PROMPT.format(context=context)
        return [
            {"role": "system", "content": prompt},
            {"role": "user",
             "content": "<query>\nAnalyze the context and suggest improvements.\n</query>"},
        ]
