"""編成のドメイン層。標準ライブラリと pydantic だけに依存する。"""

from newscast.curation.domain.dedup import group_duplicates, normalize_title, normalize_url
from newscast.curation.domain.errors import ArticlesUnavailableError
from newscast.curation.domain.lineup_rules import CurationOutcome, build_lineup
from newscast.curation.domain.models import Corner, CurationSettings, DedupSettings, ScoringSettings
from newscast.curation.domain.planning import planned_minutes
from newscast.curation.domain.ports import TitleSimilarity
from newscast.curation.domain.scoring import POSITION, attention_scores

__all__ = [
    "POSITION",
    "ArticlesUnavailableError",
    "Corner",
    "CurationOutcome",
    "CurationSettings",
    "DedupSettings",
    "ScoringSettings",
    "TitleSimilarity",
    "attention_scores",
    "build_lineup",
    "group_duplicates",
    "normalize_title",
    "normalize_url",
    "planned_minutes",
]
