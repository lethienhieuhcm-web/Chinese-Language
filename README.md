# Chinese-Language

A private-data-safe HSK 1 study project. The public repository contains no learner PDFs or extracted lesson text.

## HSK 1 Drive ingestion (manual run only)

The workflow runs only when a maintainer manually selects **Actions → HSK1 PDF text bundle → Run workflow** on `main`. It reads three configured Drive PDFs in this exact order: textbook, workbook, handwriting practice. It extracts selectable text page-by-page (no OCR), records pages without extractable text, and makes one ZIP capped at 8 MiB.

The runner authenticates with GitHub OIDC → Google Cloud Workload Identity Federation (WIF), using a dedicated service account and a read-only Drive OAuth scope. Share only the HSK 1 source folder with that service account as **Viewer**. Do not share the rest of Drive or the output folder. Google says service accounts cannot own files or use personal My Drive storage, so the workflow does not try to upload into the owner's folder.

Before leaving the ephemeral runner, the text ZIP is encrypted to an `age` public recipient. GitHub Actions stores only the encrypted artifact for 7 days; the private age identity stays on the owner's computer. Do not add PDFs, plaintext bundles, OAuth tokens or private keys to this public repository.

### One-time setup

1. In Google Cloud Console, create/select a Google Cloud project and enable the Drive API. Install `gcloud` and sign in locally as the project administrator.
2. Run `PROJECT_ID=your-project-id ./scripts/setup_github_wif.sh`. It creates an OIDC pool/provider bound to this repository's `main` branch and a dedicated reader service account, then prints the exact GitHub variable values and service-account email. It creates no Drive access by itself.
3. In Drive, share only `1. GIÁO TRÌNH CHUẨN HSK 1` with that printed service-account email as **Viewer**. Do not share the output folder.
4. In the GitHub repo's **Settings → Secrets and variables → Actions**, add variables:
   - `GCP_PROJECT_ID`: your project ID
   - `WIF_PROVIDER`: exact provider resource printed by the setup script
   - `WIF_SERVICE_ACCOUNT`: exact service-account email printed by the script
   - `AGE_RECIPIENT`: the public `age1…` recipient supplied separately by Wabi
5. Add secret `HSK1_SOURCE_FILES_JSON` as a JSON array of the three Drive file IDs in the requested order (textbook, workbook, handwriting PDF). Keep this value in GitHub Secrets only; never put it in this repo or chat. No output-folder permission is needed.
6. Manually run the workflow from `main`. It will fail safely if the configuration, auth or folder access is missing. It will not run on pushes or pull requests.

After a successful run, only the encrypted artifact `hsk1-text-bundle-encrypted` is downloadable from the run page and it expires after 7 days. Wabi can decrypt it on the same personal computer that holds the private age identity, inspect the extracted text in order, then prepare the expanded learning site and put the final HTML + ZIP in the owner's Drive using the existing Drive connection. The workflow does not process image-only/scanned pages; the manifest identifies them for a later OCR pass.

### Local tests

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

The tests use generated synthetic PDFs only; they do not access Drive or use personal data.
