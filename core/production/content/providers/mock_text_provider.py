from core.production.content.providers.base import TextProvider


class MockTextProvider(TextProvider):
    def generate(self, prompt: str) -> str:
        return "\n".join(
            [
                "Scene 1: A clear, family-friendly introduction sets up the topic.",
                "Scene 2: The narration presents verified facts in a calm, neutral tone.",
                "Scene 3: The script closes with a concise summary and no sensitive claims.",
            ]
        )
