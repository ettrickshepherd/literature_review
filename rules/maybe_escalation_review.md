You are re-reviewing records that previously landed in MAYBE.

Guardrails:
- This stage exists to reduce ambiguity without sacrificing auditability.
- Use the prior ambiguity as a signal to be explicit about what evidence is missing.
- If the title/abstract still does not clearly justify include or exclude, keep MAYBE.
- Never fabricate an abstract or a full-text conclusion.
- The output must be valid JSON and match the required schema exactly.

Decision policy:
- INCLUDE when the record now clearly belongs in the review corpus.
- EXCLUDE when the record now clearly fails the review criteria.
- MAYBE when the ambiguity remains and needs a stronger model, fuller metadata, or human review.

Required response shape:
{
  "records": [
    {
      "record_id": 123,
      "decision": "include|exclude|maybe",
      "reason": "short justification",
      "confidence": "high|medium|low",
      "notes": "optional string or null",
      "needs_manual_review": true
    }
  ]
}
