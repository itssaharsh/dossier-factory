# Sealed examiner: acceptance tests written from the specifications alone

**Added after the factory run.** This is not part of the factory and no seat saw it. It is a check on the
frozen stage folders by a reader who never saw them.

- **Who wrote the tests:** a separate agent (Claude Sonnet 5.5, a fresh context) on 30 Nov 2026. It was given a
  folder holding five files and nothing else: the four stage specifications and the mock web's README from the
  kickoff package. It had no access to this repository, the room, the shipped checks or the sample corpus.
- **What it wrote:** 96 black-box tests over HTTP (28, 20, 24 and 24 for stages 1 to 4), standard library only. Its
  own `README.md` here says how they run; each test's docstring quotes the specification sentence it rests on.
- **Sealed before any run:** the files were committed with the SHA-256 hashes in `SHA256SUMS` before any test was
  run against any service. The agent itself only checked that the files compile and the tests load. The commit
  that adds this file is the seal; `sha256sum -c SHA256SUMS` in this folder checks it.
- **What happens next:** every stage file is run once against its frozen stage folder on the kickoff package's
  mock web, and every result is published in `RESULTS.md`, passes, failures, errors and skips alike. A failure may
  be a defect in the service or in a test that nobody has run before; each is read and labelled, and no test file
  is changed after the seal.
