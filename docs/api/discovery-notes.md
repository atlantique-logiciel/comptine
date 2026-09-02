# Sandbox API discovery notes

State as of **2026-06-01**.

## What works

- OAuth2 `client_credentials` against `https://api-edi.urssaf.fr/api/oauth/v1/token` returns a usable bearer token in <300 ms. Sample response:

  ```json
  {
    "access_token": "<43 opaque characters>",
    "token_type": "Bearer",
    "expires_in": 3600
  }
  ```

  Tokens are opaque (not JWTs).

- `GET /api/oauth/v1/.well-known/openid-configuration` confirms:
  - Issuer: `https://login.urssaf.fr`
  - Authorize / token / user_info / introspection / revocation / JWKS endpoints all under `/api/oauth/v1/…`.
  - Grant types supported: `client_credentials`, `authorization_code`, `implicit`, `refresh_token`, `password`, plus Urssaf-specific `trust_fc` and `trust_ne`.
  - Token endpoint auth method: `client_secret_post`.

## What we don't know yet

The Urssaf API gateway (Gravitee) routes each API by **context-path**. The TDPAJE context-path is **not derivable** from credentials, the partner emails, or the openid-configuration. Without the OpenAPI specification we cannot guess it.

### Patterns tested and rejected (HTTP 404 on `GET`):

```
/td-paje              /tdpaje              /tierce-declaration-paje
/tierce-declaration-pajemploi              /paje                /paje/v1
/api/td-paje          /api/tdpaje          /api/tierce-declaration-paje
/api/tierce-declaration-pajemploi          /api/paje            /api/paje/v1
/sandbox/tdpaje       /tdpaje/sandbox      /tdpaje/sb
/edi-paje             /api/edi-paje        /api/echange-edi-paje
/paje-tierce-declaration                   /api/paje-tierce-declaration
/declarant-paje       /tiers-declarant-paje
... and ~250 more variants (see scripts/probe_endpoints.py)
```

Every path returned HTML 404 from the gateway — no `Allow` header, no JSON body. The same gateway *does* serve the OAuth endpoints under `/api/oauth/v1/…`, so the host is reachable; it's the API-specific routing that's hidden.

The portal at `https://portailapi.urssaf.fr/fr/catalogue-api/prd/td-paje` is JavaScript-rendered behind a TSPD (T-Systems) WAF that rejects non-JS clients with HTTP/1.1 `Connection reset`. Loading it with Playwright is the next step.

## Categories known from data.gouv.fr and Cobham-Solutions

These are the functional categories the API exposes — endpoints are not listed publicly.

| Category | Likely operations |
|---|---|
| Mandats | CRUD on the mandate between tiers déclarant and particulier-employeur |
| Employeurs | Verify a private employer (NIR + names → Pajemploi account) |
| Salariés | Verify a domestic worker |
| Associer | Link a worker to an employer |
| Estimer | Simulate contributions for a candidate declaration (no side effects) |
| Prédéclarer | Submit a declaration in draft state |
| Déclarer | Confirm a declaration; this triggers cotisations billing |
| Bulletin | Download the official pay-slip PDF |
| Enfants éligibles | CMG (Complément de libre choix du Mode de Garde) child eligibility |

## Reference: shape of a declaration's inputs and outputs

Worked example with made-up amounts, at the rates in force at the end of 2025, for the period **2025-10-01 → 2025-10-31** (volet social `2025304X00000`, employer `Y1234567890123`, salarié `00000000000000`).

### Inputs ("Éléments pris en compte")

- Nombre d'heures effectives: 100
- Nombre d'heures normales: 100
- Nombre d'heures supplémentaires 25 %: 0
- Nombre d'heures supplémentaires 50 %: 0
- Nombre de jours de congés payés: 2,0
- Salaire brut: 1300,00 €
- Acompte: 0
- Indemnités kilométriques: 0
- Frais de transport: 40,00 €
- Date de paiement du salaire: 31/10/2025
- Option de calcul des cotisations: Salaire réel

### Computed contributions (per line)

For each line: base, employee rate %, employee amount, employer rate %, employer amount.

```
CSG + RDS non déductible    1277,25   2,900%  37,04    —
CSG déductible              1277,25   6,800%  86,85    —
Vieillesse plafonnée        1300,00   0,400%   5,20    —
Maladie                     1300,00     —      —      13,000%  169,00
Vieillesse déplafonnée      1300,00   6,900%  89,70    8,550%  111,15
(ligne sans libellé)        1300,00     —      —       2,020%   26,26
Allocs familiales           1300,00     —      —       5,250%   68,25
Accident du travail         1300,00     —      —       2,180%   28,34
FNAL                        1300,00     —      —       0,100%    1,30
CSA                         1300,00     —      —       0,300%    3,90
Formation pro               1300,00     —      —       0,850%   11,05
Dialogue social             1300,00     —      —       0,016%    0,21
Santé travail               1300,00     —      —       2,700%    5,00 (plafonné)
Retraite compl.             1300,00   4,010%  52,13    6,010%   78,13
Prévoyance                  1300,00   1,040%  13,52    2,450%   31,85
Assurance chômage           1300,00     —      —       4,000%   52,00
                                            -------          -------
TOTAL                                       284,44          586,44
```

### Outputs

- Salaire net déclaré: 1 015,56 €
- Indemnités: 40,00 €
- Salaire net déclaré (y compris indemnités) = Net à payer avant l'impôt: 1 055,56 €
- Salaire net imposable (avec exo fiscale): 1 052,60 €
- PAS: taux 1,00 %, montant 10,53 €
- Net payé: 1 045,03 €
- Montant net social: 1 015,56 €
- Cumul imposable année fiscale 2025: 3 157,80 €

### Identifier patterns

- **Volet social** (`declaration_id`): `YYYY` + `DDD` (day-of-year) + 1 letter + 5 digits.
  Examples: `2026001X00000` (Jan 1 2026), `2025304X00000` (Oct 31 2025), `2025090X00000` (Mar 31 2025).
  → The `declarer` API likely returns this verbatim.
- **N° Employeur**: `Y` + 12 digits. Stable across months for a given particulier-employeur.
- **N° Salarié**: 14 digits, left-padded with zeros.

## Next steps to unblock the endpoint map

1. **Log into the portal** at `https://portailapi.urssaf.fr/fr/catalogue-api/prd/td-paje` with a browser, open the `Tests` tab, intercept the OpenAPI fetch in DevTools (Network → XHR), save the JSON.
2. Or: file a Urssaf JIRA ticket asking for the OpenAPI/Swagger document (`docs/jira-ticket-draft.md`).
3. Update `PAYLOAD_FIELD_MAP` in `src/pajemploi/mapper.py` and the `PATH_*` constants in `src/pajemploi/api/*.py` accordingly. Tests should keep passing — only field names change.
4. Re-run `pajemploi inventory` to validate against the sandbox.
