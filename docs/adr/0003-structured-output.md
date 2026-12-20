# ADR 0003: Structured JSON findings, validated, with one retry

**Status:** accepted

**Context.** Free-text reviews cannot be checked against a diff, deduplicated or scored. The gateway already offers an output contract: a request with `x-expect: json`
makes it fail over when a provider answers HTTP 200 with junk.

**Decision.** The reply must be `{"findings": [{file, line, side, severity, confidence, reason, quote}]}`. Each finding is validated with pydantic on its own, so one bad
finding does not sink the rest (it is dropped as `invalid_schema`). If the reply as a whole is not JSON of that shape, the reviewer sends one retry that quotes the previous
reply and says what was wrong; a second failure returns **no verdict** (exit code 2) rather than a silent approve. The client sends `x-expect: json` so the gateway can do its part first.
The `quote` field is what makes the evidence check possible: line numbers alone are the thing models get wrong.

**Alternatives.** *Tool/function calling:* depends on provider support through the gateway; the plain JSON route works everywhere. *Regex-scraping prose:* brittle. *Unlimited retries:* hides a broken prompt and spends money.

**Consequences.** (+) every comment is machine-checkable; the retry path is exercised in the bench (`p_bad_json`). (-) models sometimes wrap JSON in prose or fences; `parse_findings` tolerates that, nothing more.
