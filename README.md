# apt repository

Debian packages of my projects for Debian 12 / 13, Raspberry Pi OS 12 / 13 (64-bit) and Ubuntu 24.04 / 26.04, on amd64
and arm64:

- [remove-ads](https://github.com/Lamarqe/Remove-Ads)
- [mpdcast-dab](https://github.com/Lamarqe/mpdcast-dab)

## Installation

    . /etc/os-release
    sudo curl -fo /etc/apt/sources.list.d/lamarqe.sources https://lamarqe.github.io/apt/$VERSION_CODENAME.sources
    sudo apt update
    sudo apt install remove-ads

To remove the repository, delete `/etc/apt/sources.list.d/lamarqe.sources`.

## How it works

The workflow [publish](.github/workflows/publish.yml) runs every night, after a push to this repository and on demand
(*Actions → publish → Run workflow*):

1. `repo.py plan` compares the latest commit of each project in [config.json](config.json) with the existing packages.
2. `build-package.sh` builds the missing packages, each in a container of its target system. The version is
   `<upstream version>-0~<commit time>`, followed by the target system if the package is not `Architecture: all`.
3. The packages are stored as assets of the release `pool`; only the latest version is kept. If a build fails, the previous
   version stays available.
4. `repo.py build` creates and signs the repository, which is then deployed to GitHub Pages.

GitHub disables the nightly run after 60 days without activity in this repository. It can be enabled again in *Actions*.

**Add a package:** the project needs a `debian/` directory. Add it to `packages` in `config.json`; `architecture` is `all` or
`any`, as in `debian/control`. The name must be that of the binary package.

**Remove a package:** delete it from `config.json` and from the assets of the release `pool`.

## Setup

1. Create a signing key without passphrase, only for this repository:

       export GNUPGHOME=$(mktemp -d)
       gpg --batch --passphrase '' --quick-gen-key "Lamarqe apt repository" ed25519 sign never
       gpg --armor --export-secret-keys > ~/apt-signing-key.asc

   Keep a backup of the file in a safe place. With a new key, all users have to download the `.sources` file again.
2. *Settings → Secrets and variables → Actions*: add the content of the file as repository secret `APT_SIGNING_KEY`.
3. *Settings → Pages*: select *GitHub Actions* as source.
