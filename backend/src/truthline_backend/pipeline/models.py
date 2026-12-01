"""Data passed between pipeline stages and sent to the app.

These models are the source of truth for the app <-> backend contract.
JSON uses camelCase keys; timestamps are UTC ISO-8601.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Base model that serializes field names as camelCase."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Verdict(StrEnum):
    """The four verdicts. Do not add, remove or rename any."""

    TRUE = "true"
    FALSE = "false"
    MISLEADING = "misleading"
    UNVERIFIABLE = "unverifiable"


class TranscriptSegment(CamelModel):
    """A piece of transcript text, whatever input mode produced it.

    `transcription_ms` is how long speech-to-text took to produce it, 0 if it
    didn't come from audio. It only feeds `StageTimings`, so it isn't sent to
    the app.
    """

    id: str
    text: str
    start_time: datetime
    end_time: datetime
    transcription_ms: float = Field(default=0.0, exclude=True)


class Claim(CamelModel):
    """A checkable factual claim found in a transcript segment."""

    id: str
    segment_id: str
    text: str


class Source(CamelModel):
    """A piece of web evidence for or against a claim."""

    url: str
    title: str
    snippet: str
    # How reliable the site is, from 0 to 1 (`NEWS_SOURCE_QUALITY`), or None
    # if the site isn't rated.
    quality: float | None = None


# https://en.wikipedia.org/wiki/Wikipedia:Reliable_sources/Perennial_sources
NEWS_SOURCE_QUALITY: dict[str, float] = {
    # Wire services
    "apnews.com": 0.95,
    "reuters.com": 0.95,
    "afp.com": 0.93,
    # Major newspapers and broadcasters
    "bbc.com": 0.92,
    "bbc.co.uk": 0.92,
    "nytimes.com": 0.92,
    "wsj.com": 0.92,
    "washingtonpost.com": 0.90,
    "theguardian.com": 0.88,
    "economist.com": 0.92,
    "ft.com": 0.92,
    "bloomberg.com": 0.90,
    "npr.org": 0.90,
    "pbs.org": 0.90,
    "abcnews.go.com": 0.88,
    "cbsnews.com": 0.88,
    "nbcnews.com": 0.88,
    "cnn.com": 0.82,
    "msnbc.com": 0.78,
    "politico.com": 0.85,
    "theatlantic.com": 0.85,
    "newyorker.com": 0.88,
    "time.com": 0.85,
    "latimes.com": 0.88,
    "usatoday.com": 0.82,
    "independent.co.uk": 0.80,
    "telegraph.co.uk": 0.80,
    "thetimes.co.uk": 0.85,
    "aljazeera.com": 0.75,
    "dw.com": 0.85,
    "thehill.com": 0.75,
    "axios.com": 0.82,
    "propublica.org": 0.92,
    "businessinsider.com": 0.65,
    "vox.com": 0.70,
    "slate.com": 0.70,
    "thehindu.com": 0.80,
    "timesofindia.indiatimes.com": 0.55,
    "scmp.com": 0.65,
    "haaretz.com": 0.80,
    # Blended: reliability varies by topic, author type, or era
    "forbes.com": 0.50,  # staff ~0.75, contributors ~0.25
    "foxnews.com": 0.30,  # ~0.55 non-politics/science, ~0.25 politics/science
    "newsweek.com": 0.55,  # pre-2013 ~0.80, post-2013 ~0.55
    "huffpost.com": 0.55,  # staff ok, contributors weak
    "salon.com": 0.50,  # news ~0.60, opinion ~0.35
    # Marginal / no consensus
    "buzzfeednews.com": 0.70,
    "vice.com": 0.55,
    "thedailybeast.com": 0.55,
    "nypost.com": 0.40,
    "motherjones.com": 0.65,
    "nationalreview.com": 0.60,
    "thefederalist.com": 0.30,
    "theintercept.com": 0.65,
    "jacobin.com": 0.50,
    "reason.com": 0.60,
    "washingtonexaminer.com": 0.50,
    "washingtontimes.com": 0.35,
    "alarabiya.net": 0.50,
    # Generally unreliable
    "express.co.uk": 0.20,
    "mirror.co.uk": 0.25,
    "metro.co.uk": 0.30,
    "breitbart.com": 0.05,
    "rt.com": 0.05,
    "sputniknews.com": 0.05,
    "presstv.ir": 0.05,
    # Deprecated
    "dailymail.co.uk": 0.08,
    "thesun.co.uk": 0.08,
    "theepochtimes.com": 0.03,
    "newsmax.com": 0.05,
    "oann.com": 0.03,
    "dailycaller.com": 0.12,
    "thegatewaypundit.com": 0.02,
    "infowars.com": 0.00,
    "occupydemocrats.com": 0.05,
    "dailywire.com": 0.15,
    ### MORE ###
    # Space and physical science agencies
    "nasa.gov": 0.97,
    "esa.int": 0.95,
    "noaa.gov": 0.96,
    "usgs.gov": 0.96,
    "nist.gov": 0.96,
    "cern.ch": 0.95,
    # Health and medicine
    "nih.gov": 0.96,
    "cdc.gov": 0.93,
    "who.int": 0.92,
    "fda.gov": 0.92,
    "nhs.uk": 0.92,
    "mayoclinic.org": 0.88,
    "clevelandclinic.org": 0.85,
    "cochranelibrary.com": 0.96,
    "webmd.com": 0.55,
    "healthline.com": 0.55,
    "verywellhealth.com": 0.50,
    "mercola.com": 0.05,
    "naturalnews.com": 0.00,
    # Government statistics and data
    "census.gov": 0.96,
    "bls.gov": 0.96,
    "data.gov": 0.92,
    "eurostat.ec.europa.eu": 0.95,
    "ons.gov.uk": 0.95,
    "worldbank.org": 0.90,
    "imf.org": 0.90,
    "oecd.org": 0.92,
    "un.org": 0.88,
    "cia.gov": 0.80,  # World Factbook: good, but a government source
    "ourworldindata.org": 0.88,
    "statista.com": 0.60,
    # Academic publishers and indexes
    "nature.com": 0.96,
    "science.org": 0.96,
    "cell.com": 0.95,
    "thelancet.com": 0.95,
    "nejm.org": 0.96,
    "bmj.com": 0.94,
    "jamanetwork.com": 0.94,
    "pnas.org": 0.93,
    "springer.com": 0.88,
    "sciencedirect.com": 0.88,
    "wiley.com": 0.88,
    "tandfonline.com": 0.85,
    "jstor.org": 0.92,
    "pubmed.ncbi.nlm.nih.gov": 0.90,  # index; quality varies by paper
    "scholar.google.com": 0.75,  # index; quality varies by paper
    "arxiv.org": 0.55,  # preprints, not peer reviewed
    "biorxiv.org": 0.50,
    "medrxiv.org": 0.50,
    "ssrn.com": 0.55,
    "researchgate.net": 0.45,
    "academia.edu": 0.40,
    "mdpi.com": 0.55,
    "frontiersin.org": 0.65,
    # Universities and educational reference
    "mit.edu": 0.93,
    "harvard.edu": 0.93,
    "stanford.edu": 0.93,
    "ox.ac.uk": 0.93,
    "cam.ac.uk": 0.93,
    "berkeley.edu": 0.92,
    "britannica.com": 0.88,
    "merriam-webster.com": 0.92,
    "oed.com": 0.95,
    "plato.stanford.edu": 0.95,
    "khanacademy.org": 0.85,
    "smithsonianmag.com": 0.85,
    "si.edu": 0.93,
    "nationalgeographic.com": 0.85,
    "scientificamerican.com": 0.88,
    "newscientist.com": 0.82,
    "quantamagazine.org": 0.90,
    "popularmechanics.com": 0.65,
    # Law and government primary sources
    "supremecourt.gov": 0.97,
    "congress.gov": 0.96,
    "whitehouse.gov": 0.80,  # authoritative on itself, partisan otherwise
    "gov.uk": 0.92,
    "europa.eu": 0.92,
    "law.cornell.edu": 0.92,
    "courtlistener.com": 0.88,
    # Fact-checkers
    "snopes.com": 0.80,
    "politifact.com": 0.80,
    "factcheck.org": 0.88,
    "fullfact.org": 0.88,
    # Think tanks and NGOs
    "pewresearch.org": 0.93,
    "brookings.edu": 0.82,
    "rand.org": 0.85,
    "gallup.com": 0.88,
    "amnesty.org": 0.80,
    "hrw.org": 0.80,
    "icrc.org": 0.88,
    "redcross.org": 0.80,
    "heritage.org": 0.30,
    "splcenter.org": 0.65,
    "adl.org": 0.70,
    # Tech and developer documentation
    "developer.mozilla.org": 0.93,
    "docs.python.org": 0.95,
    "kernel.org": 0.95,
    "w3.org": 0.95,
    "ietf.org": 0.95,
    "docs.microsoft.com": 0.88,
    "learn.microsoft.com": 0.88,
    "developer.apple.com": 0.88,
    "stackoverflow.com": 0.65,  # crowdsourced, but voted and curated
    "github.com": 0.55,  # depends on the repo
    "medium.com": 0.35,
    "towardsdatascience.com": 0.40,
    # Encyclopedias, wikis and reference
    "wikipedia.org": 0.55,  # tertiary, not citable per its own policy
    "wikidata.org": 0.50,
    "wikihow.com": 0.40,
    "fandom.com": 0.25,
    "tvtropes.org": 0.20,
    "imdb.com": 0.30,
    "rottentomatoes.com": 0.45,
    "metacritic.com": 0.50,
    "goodreads.com": 0.25,
    "findagrave.com": 0.25,
    "ancestry.com": 0.30,
    "genius.com": 0.30,
    # Social media and user-generated content
    "reddit.com": 0.20,
    "quora.com": 0.20,
    "x.com": 0.15,
    "twitter.com": 0.15,
    "facebook.com": 0.15,
    "instagram.com": 0.12,
    "tiktok.com": 0.10,
    "youtube.com": 0.35,  # depends on the channel
    "tumblr.com": 0.12,
    "4chan.org": 0.02,
    "knowyourmeme.com": 0.20,
    # Commercial, SEO and content-farm sites
    "investopedia.com": 0.70,
    "nerdwallet.com": 0.60,
    "bankrate.com": 0.60,
    "ehow.com": 0.20,
    "answers.com": 0.20,
    "buzzfeed.com": 0.35,
    "ranker.com": 0.20,
    "worldometers.info": 0.55,
    "amazon.com": 0.30,  # fine for product facts, not rankings or reviews
    "yelp.com": 0.35,
    "tripadvisor.com": 0.35,
    # bonus
    "history.com": 0.70,
    "energy.gov": 0.80,
}


class PoliticalLean(StrEnum):
    """Which way a politically charged claim's wording leans."""

    LEFT = "left"
    NEUTRAL = "neutral"
    RIGHT = "right"


class PoliticalBias(CamelModel):
    """How a politically charged claim is framed, next to its verdict.

    `lean` is about the wording, not whether the claim is true. It's the LLM's
    estimate, not a judgement of the speaker. It's a separate output from the
    verdict, so the four verdicts don't change.
    """

    topic: str
    lean: PoliticalLean
    reason: str


class Fallacy(StrEnum):
    """The logical fallacies a claim can be flagged for. A short fixed list."""

    CHERRY_PICKING = "cherryPicking"
    FALSE_CAUSE = "falseCause"
    HASTY_GENERALIZATION = "hastyGeneralization"
    APPEAL_TO_AUTHORITY = "appealToAuthority"
    FALSE_DILEMMA = "falseDilemma"
    SLIPPERY_SLOPE = "slipperySlope"


class FallacyFlag(CamelModel):
    """A likely flaw in a claim's reasoning, shown next to its verdict.

    It's a separate output from the verdict, so the four verdicts don't change.
    """

    kind: Fallacy
    reason: str


class VerificationResult(CamelModel):
    """The final verdict for a claim, as shown on its claim card.

    `confidence` is an estimate from 0 to 100 (`pipeline/source_quality.py`),
    adjusted to how often verdicts like it were right on the evaluation set
    (`pipeline/calibration.py`). It's None if the claim couldn't be checked.
    `uncalibrated_confidence` is the number before that adjustment. It isn't
    sent to the app, only kept for the evaluation scripts to refit against.
    `political_bias` is only set for politically charged claims, and `fallacy`
    only when the claim's reasoning has a clear flaw.
    """

    claim_id: str
    verdict: Verdict
    explanation: str
    sources: list[Source] = Field(default_factory=list)
    confidence: int | None = None
    uncalibrated_confidence: int | None = Field(default=None, exclude=True)
    political_bias: PoliticalBias | None = None
    fallacy: FallacyFlag | None = None


class ClaimStatus(StrEnum):
    """Where a claim card is: still being checked, or verified."""

    CHECKING = "checking"
    VERIFIED = "verified"


class StageTimings(CamelModel):
    """How long each stage took for one claim, in milliseconds.

    `transcription_ms` runs from the end of the claim's audio chunk (the pause
    the backend cut it at) to its transcript, and is 0 for text that skipped
    speech-to-text. `total_ms` runs from that same point to the verdict. Both
    include waiting (for example on rate limits), so `total_ms` can be more
    than the stages added up. The time spent speaking the chunk isn't counted.
    """

    transcription_ms: float = 0.0
    detection_ms: float
    retrieval_ms: float
    verification_ms: float
    total_ms: float


class LinkTextRequest(CamelModel):
    """A link whose text the app wants to check."""

    url: HttpUrl


class LinkText(CamelModel):
    """The readable text of a web page or a video's transcript.

    `text` is cut to what's worth checking in one go, and `total_chars` is how
    much there was before that, so the app can say when it's only part of it.
    """

    title: str
    text: str
    total_chars: int


# Messages the backend streams to the app, one per WebSocket text frame. The
# `type` field says which kind each one is.


class TranscriptSegmentMessage(CamelModel):
    """A new piece of the live transcript."""

    type: Literal["transcriptSegment"] = "transcriptSegment"
    segment: TranscriptSegment


class ClaimDetectedMessage(CamelModel):
    """A claim was found and is now being checked."""

    type: Literal["claimDetected"] = "claimDetected"
    claim: Claim
    status: Literal[ClaimStatus.CHECKING] = ClaimStatus.CHECKING


class ClaimVerifiedMessage(CamelModel):
    """A claim's check finished. Its card updates in place to the verdict."""

    type: Literal["claimVerified"] = "claimVerified"
    result: VerificationResult
    status: Literal[ClaimStatus.VERIFIED] = ClaimStatus.VERIFIED
    timings: StageTimings


class ErrorMessage(CamelModel):
    """Something went wrong. If `fatal`, the session is over."""

    type: Literal["error"] = "error"
    message: str
    fatal: bool = False


StreamMessage = Annotated[
    TranscriptSegmentMessage
    | ClaimDetectedMessage
    | ClaimVerifiedMessage
    | ErrorMessage,
    Field(discriminator="type"),
]


class StopMessage(CamelModel):
    """Sent by the app as a text frame when the user stops listening.

    The backend finishes transcribing and checking what it already has, then
    closes the connection.
    """

    type: Literal["stop"] = "stop"


class TextMessage(CamelModel):
    """Sent by the app as a text frame with a sentence the user typed.

    The backend checks it like a transcribed segment, skipping speech-to-text,
    so the pipeline can be tried without a working microphone.
    """

    type: Literal["text"] = "text"
    text: str
