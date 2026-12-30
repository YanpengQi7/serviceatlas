"""QuestionAnswerer — compose context, call the LLM, validate citations."""

from __future__ import annotations

import re
from dataclasses import dataclass

from serviceatlas.config import Config
from serviceatlas.llm.client import LLMClient, get_client
from serviceatlas.llm.prompts import SYSTEM_PROMPT, ask_user_prompt, onboarding_user_prompt
from serviceatlas.store import MetadataStore
from serviceatlas.wiki.citations import pack_sources, render_references, validate_citations

# Heuristic trigger for onboarding-doc generation.
_ONBOARDING_HINTS = ("onboarding", "new hire", "new-hire", "get started", "ramp up")


@dataclass
class Answer:
    text: str
    references: str
    valid_citations: int

    def render(self) -> str:
        return f"{self.text}\n\n## Source References\n{self.references}"


def is_onboarding_question(question: str) -> bool:
    q = question.lower()
    return any(hint in q for hint in _ONBOARDING_HINTS)


class QuestionAnswerer:
    def __init__(self, config: Config, store: MetadataStore, client: LLMClient | None = None):
        self.config = config
        self.store = store
        self.client = client or get_client(config)

    def answer(self, question: str) -> Answer:
        from serviceatlas.ask.retriever import WikiRetriever  # local import avoids cycle

        retriever = WikiRetriever(self.config.docs_dir, self.store)
        retrieval = retriever.retrieve(question)

        packet = pack_sources(retrieval.chunks)
        sources_block = packet.render()
        if self.client is None:
            listing = "\n".join(f"- `{s.ref}`" for s in packet.sources)
            return Answer(
                text="No model configured, so there is no written answer. "
                     "These places match the words of the question best.",
                references=listing or "_No match._",
                valid_citations=len(packet.sources),
            )
        # [S1] in a generated page means that page's first source, not ours. Left
        # in, the model could copy it and it would pass validation as our S1.
        wiki_context = re.sub(r"`?\[S\d+\]`?", "", retrieval.wiki_context)

        if is_onboarding_question(question):
            user = onboarding_user_prompt(wiki_context, sources_block)
        else:
            user = ask_user_prompt(question, wiki_context, sources_block)

        raw = self.client.complete(SYSTEM_PROMPT, user)
        result = validate_citations(raw, packet, self.config.root)
        references = render_references(result.valid_ids, packet)

        return Answer(
            text=result.text.strip(),
            references=references,
            valid_citations=len(result.valid_ids),
        )
