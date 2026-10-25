# Actual adversarial execution results

All workers ran after the production commit/code/configuration freeze. Expected results were supplied only to the external observer/comparator, never to application extraction.

Every exact command is in `measurements.json` under the same case ID; each source mutation and its caller-bound digest/length is frozen in `freeze.json`. Unmodified stdout is linked below. Actual authority/restriction snapshots are in each Run or observer-labelled restriction record.

Ordinary CLI failures exit 1 or 2. Fault-injection observers exit 0 when they have recorded the actual failed application exercise; this is not a successful analytical Run. In the two restriction cases, one authorized setup Claim predates the new restriction. Recovery produces zero new Claims and does not erase the earlier historical Claim.

| Case | Mutation / injection | Effective grants and restrictions | Expected → actual new admitted Claims | Actual failure / result |
| --- | --- | --- | --- | --- |
| [original](original.stdout) | unchanged original; caller-bound frozen version; full explicit local grants/restrictions | Explicit full local harness grants and source operations for this version; no external/AI grant | 1 → 1 | v0.3/F1 semantic and original-byte MATCH; new signature-date wording |
| [recovery](recovery.stdout) | new CLI process; all repository document/source reads denied; stored original only | Explicit full local harness grants and source operations for this version; no external/AI grant | 1 → 1 | v0.3/F1 semantic and original-byte MATCH; new signature-date wording |
| [negated-occupation](negated-occupation.stdout) | prepend It is false that to the original occupation clause | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: inconsistent_or_unsupported_occupation; admit: required successful inputs unavailable: extract |
| [void-signature](void-signature.stdout) | insert the exact review void/obsolete notice as first signatureDetails child | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: unsupported_signature_context; admit: required successful inputs unavailable: extract |
| [contradictory-role](contradictory-role.stdout) | change first signature role while retaining occupation; correct new version pin | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: inconsistent_or_unsupported_occupation; admit: required successful inputs unavailable: extract |
| [malformed-xml](malformed-xml.stdout) | remove root closing tag | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: malformed_xml; admit: required successful inputs unavailable: extract |
| [external-dtd](external-dtd.stdout) | insert an external DTD declaration; network denied by observation hook | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: dtd_or_entity_forbidden; admit: required successful inputs unavailable: extract |
| [different-event-date](different-event-date.stdout) | change only event date; supported-profile equality restriction, not SEC validity | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: unsupported_event_signature_date_difference; admit: required successful inputs unavailable: extract |
| [test-status](test-status.stdout) | LIVE to TEST | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: unsupported_sec_submission_status; admit: required successful inputs unavailable: extract |
| [duplicate-details](duplicate-details.stdout) | add empty second details container | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: unsupported_signature_context; admit: required successful inputs unavailable: extract |
| [qualified-title-attribute](qualified-title-attribute.stdout) | add status=void attribute to first title | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: missing_or_ambiguous_sec_field; admit: required successful inputs unavailable: extract |
| [modified-old-pin](modified-old-pin.stdout) | modified source under unchanged original digest/length pin | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | acquire: expected/actual content version mismatch; extract: required successful inputs unavailable: acquire; admit: required successful inputs unavailable: extract |
| [missing-original](missing-original.stdout) | absent local file | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | acquire: original not found; extract: required successful inputs unavailable: acquire; admit: required successful inputs unavailable: extract |
| [denied-storage-read](denied-storage-read.stdout) | fresh caller explicitly lacks storage READ grant; no stdout payload | Storage READ grant absent; no original payload disclosed | 0 → 0 | Storage refused: denied |
| [evidence-contradicts](evidence-contradicts.stdout) | replace only proposed Evidence.role with contradicts | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: invalid_sec_proposal_contract; admit: required successful inputs unavailable: extract |
| [evidence-context](evidence-context.stdout) | replace only proposed Evidence.role with context | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: invalid_sec_proposal_contract; admit: required successful inputs unavailable: extract |
| [evidence-qualifies](evidence-qualifies.stdout) | replace only proposed Evidence.role with qualifies | Explicit full local harness grants and source operations for this version; no external/AI grant | 0 → 0 | extract: invalid_sec_proposal_contract; admit: required successful inputs unavailable: extract |
| [revoked-admit](revoked-admit.stdout) | revoke current Core ADMIT grant at admit boundary | Full source restrictions; current Core ADMIT grant revoked at admission boundary | 0 → 0 | admit: current test authorization denied |
| [retention-policy](retention-policy.stdout) | retain with READ/PERSIST-only current source restriction, then attempt broad-grant recovery | Current caller has broad analytical grants; retained and recovered source permits only READ/PERSIST | 0 → 0 | current_sec_authority_or_presentation_unavailable |
| [stored-restriction](stored-restriction.stdout) | store READ/PERSIST-only restriction through existing storage API, then broad-grant recovery | Current caller has broad analytical grants; retained and recovered source permits only READ/PERSIST | 0 → 0 | current_sec_authority_or_presentation_unavailable |

Additional focused regression cases and the exact mutation/injection code are in `tests/test_sec_role.py` (`test_review_*`). The full focused output is `focused.txt`:

- Removing each of PROCESS, PROPOSE, ADMIT, CONSUME and REFERENCE from stored restrictions: fresh broad grants cannot reach admission.
- Retention denied by recorded Run restriction or unavailable current restriction: no store is created.
- Missing, incompatible, unknown-operation or duplicate restriction metadata: recovery refuses, with no new Claim.
- Rebound obsolete occupation, withdrawn mixed text, void XML comment and title attribute: extraction fails, zero Claims.
- Producer-forged quote, source version and location: no admission.
- Changed parser environment under an accepted definition: preflight refuses.
- Existing malformed XML, entity/DTD, schema/PI/XInclude, budget, cancellation, source integrity and revocation cases remain covered.

These are exercised tests, not a statement that all XML, English qualifications, lifecycle failures or SEC formats have been assessed. The baseline original and generic business-context controls also pass.
