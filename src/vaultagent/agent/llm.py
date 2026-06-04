# src/vaultagent/agent/llm.py
import litellm
from litellm import Router
from vaultagent.config import Config

SYSTEM_PROMPT = """你是一个知识库助手。请仅根据以下参考内容回答问题。

参考内容：
{context}

要求：
- 仅依据参考内容回答，不要编造
- 如果参考内容不足以回答，明确说明
- 回答末尾列出引用的来源文件"""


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
        self._default_model = model_list[0]["model_name"]

    async def generate(self, messages: list[dict]) -> str:
        response = await litellm.acompletion(
            model=self._default_model,
            messages=messages,
            router=self._router,
        )
        return response.choices[0].message.content

    def build_context(self, results) -> str:
        parts = []
        for i, sr in enumerate(results, 1):
            parts.append(f"[{i}] (来源: {sr.chunk.note_id})\n{sr.chunk.content}")
        return "\n\n".join(parts)

    def build_messages(self, query: str, results) -> list[dict]:
        context = self.build_context(results)
        prompt = SYSTEM_PROMPT.format(context=context)
        return [
            {"role": "system", "content": prompt},
            {"role": "user", "content": query},
        ]
