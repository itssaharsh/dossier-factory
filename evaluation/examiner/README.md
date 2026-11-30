# Dossier black-box acceptance tests

These tests were written from the four stage specifications and the mock web README only, with no sight of any
implementation. Each test method's docstring names the specification file and section it rests on and quotes the
sentence. Where the sample corpus matters, the tests discover facts through the service and the mock's documented
admin API (call log, epoch, faults) rather than assuming them: they build the example domains the specifications use
(`acme-robotics.test`, `brightgear.test`), check what the service reports, and skip a test (not fail it) when the
corpus offers no suitable company. Cost, excerpt and citation checks compare the service's answers with the mock's
call log. Browser screens are not tested.

## Environment variables

| Variable | Meaning |
|---|---|
| `SERVICE_URL` | Base URL of the service under test for that stage (default `http://localhost:8000`) |
| `MOCK_URL` | Base URL of the mock web (default `http://localhost:8080`) |
| `MOCK_ADMIN_TOKEN` | The mock's admin token (default `local-admin`) |
| `DOSSIER_DOMAINS` | Optional, comma separated extra company domains to try when looking for companies in the corpus |

The service must be started with its provider variables pointing at the mock. Tests reset the service
(`POST /_test/reset`) and the mock (`POST /_mock/reset`) themselves; run one stage at a time against one service.

## Running

```sh
cd tests
SERVICE_URL=http://localhost:8000 MOCK_URL=http://localhost:8080 MOCK_ADMIN_TOKEN=local-admin \
  python3 -m unittest test_stage_1 -v      # likewise test_stage_2, test_stage_3, test_stage_4
```

Python 3.12, standard library only. Allow several minutes per stage: builds are waited on (up to 60 s each) and some
tests keep a build running on purpose with the mock's delay fault.

## Tests per stage

| Stage | Tests |
|---|---|
| 1 | 28 |
| 2 | 20 |
| 3 | 24 |
| 4 | 24 |

Stage 3 and 4 service builds must also satisfy the earlier stages; the stage files test mainly what each stage adds
(`test_stage_4.py` imports helper functions from `test_stage_3.py`, and every file uses `common.py`).
