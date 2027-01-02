# GitHub manual • Pehle project se pehle merge tak

[Repository](https://github.com/Akash-reach99/imageRecognition) · [Pehla merged PR](https://github.com/Akash-reach99/imageRecognition/pull/1) · [Contribution graph](https://github.com/Akash-reach99)

**Roz ka kaam** → [Step 3](#3-daily-work) → [Step 4](#4-pull-request-aur-merge) → [Step 5](#5-merge-verify-karo). Naya project bana rahe ho toh Step 1 se shuru karo.

> PowerShell mein ek block ek baar chalao. Har step ka output check karo. UPPERCASE placeholders ko apni values se replace karo. Password, token ya API key kisi command mein paste mat karo.

## 1. GitHub settings

| Kahan dekho | Kya karna hai | Kyun |
|---|---|---|
| [Account → Emails](https://github.com/settings/emails) | Email verify karo. Privacy ke liye GitHub ka exact `noreply` address copy kar sakte ho. | GitHub commit ke author email se profile identify karta hai. |
| [Password and authentication](https://github.com/settings/security) | 2FA enable karo. Recovery codes ko repo se bahar safe rakho. | Account recover karne mein madad milegi. |
| New repository → Visibility | Personal experiments ke liye pehle Private. Public karne se pehle files **aur purani history** check karo. | Public repo ka code koi bhi dekh aur clone kar sakta hai. |
| Repo → Settings → General | Default branch `main` check karo. Pull Requests mein **Allow merge commits** enable rakho agar individual commits preserve karne hain. | Is project mein hum normal merge use karte hain. |
| Repo → Settings → Rules → Rulesets | Agar available ho toh `main` ke liye PR require karo aur force push block karo. | Solo project mein required approvals tabhi rakho jab doosra reviewer available ho. |
| Repo → Settings → Collaborators | Review ke liye sirf zaroori access do. Public repo dekhne ke liye invite ki zarurat nahi. | Write access se doosra person code change kar sakta hai. |

**Git** laptop par versions sambhalta hai. **GitHub** par repo ki online copy hoti hai. `origin` us online repo ka short name hai. `main` accepted version hai. Branch par alag kaam kar sakte ho.

## 2. Naya project ya existing repo

**Sirf apna case choose karo.** Agar folder mein pehle se Git hai, `git init` aur `git remote add` repeat mat karo.

### A. Existing project

Folder File Explorer mein kholo. Address bar mein `powershell.exe` likh kar Enter dabao. Pehle check karo ki terminal sahi repo mein hai.

```powershell
git rev-parse --show-toplevel
git status -sb
git remote
git log -1 --oneline
```

Naye laptop par pehli baar copy chahiye toh parent folder mein ye chalao.

```powershell
git clone https://github.com/Akash-reach99/imageRecognition.git
Set-Location imageRecognition
```

### B. Bilkul naya local project

1. [New repository](https://github.com/new) par short naam aur clear description do. Local code pehle se hai toh GitHub par README, license aur .gitignore auto-create karne ke options chhod do. Isse do alag starting commits nahi banenge.
2. Project folder mein README.md banao. Purpose, setup, run command, screenshots, features aur known limitations likho. License tab choose karo jab sharing permissions decide kar lo.
3. Pehle commit se pehle .gitignore banao. Python project ke liye ye starting example hai. Is block ko file mein likho.

```gitignore
.env
.env.*
!.env.example
venv/
.venv/
__pycache__/
instance/
*.db
*.sqlite*
*.key
*.pem
*.log
```

.env.example mein sirf placeholders rakho. Personal uploads, private photos aur local backups ke folders bhi ignore karo.

```powershell
git init -b main
git remote add origin https://github.com/OWNER/REPO.git
```

### Dono cases mein commit identity check karo

```powershell
git config user.name
git config user.email
```

Agar value missing ya galat hai toh **isi repo** ke liye set karo. Naam display ke liye hai. Email Step 1 se lo. Login aur commit identity alag settings hain.

```powershell
git config --local user.name "YOUR NAME"
git config --local user.email "YOUR_GITHUB_COMMIT_EMAIL"
```

**Sirf case B mein** pehla commit aur push karo. Git sign-in maange toh browser mein intended GitHub account verify karo.

```powershell
git check-ignore -v .env
git status --short
git add -- README.md .gitignore
git diff --cached
```

Diff clean hai toh aage badho. Abhi sirf do files upload hongi. Baaki code Step 3 se add karo.

```powershell
git commit -m "docs: document project setup and ignore local files"
git push -u origin main
```

## 3. Daily work

**Start** — current branch aur pending files check karo.

```powershell
git status -sb
git fetch origin
git branch -vv
```

Agar pending files hain toh pehle unhe review karo. Clean working tree par hi neeche ka branch switch karo.

**AI Image Suite** mein existing `preview/vercel` branch use karo. Last merge ke baad `main` ke updates bhi le lo.

```powershell
git switch preview/vercel
git pull --ff-only origin preview/vercel
git merge --ff-only origin/main
```

Agar last command fast-forward refuse kare toh [Step 6](#6-common-problems) dekho. Kisi aur project mein naya feature start karne ke liye upar ke block ki jagah ye example use karo.

```powershell
git switch main
git pull --ff-only origin main
git switch -c feature/photo-crop
```

**Edit aur test** — ek meaningful improvement karo. Is project ke tests Windows PowerShell mein aise run hote hain.

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -q
git status --short
git diff
git ls-files -- .env .env.supabase
```

Last command ka expected output blank hai. `git diff` mein untracked files ka content nahi dikhta. New files ko alag se kholo aur check karo.

**Stage** — example mein README change kiya hai. Actual kaam ke hisaab se filenames replace karo.

```powershell
git add -- README.md
git diff --cached --stat
git diff --cached --check
git diff --cached
```

`--check` whitespace issues dhoondhta hai. Secrets ke liye khud diff dekho. Agar galat file stage ho gayi, `git restore --staged -- FILE` se staging se hatao. Local edits rahenge.

**Commit aur push** — commit laptop par snapshot banata hai. Push usse GitHub tak bhejta hai. Branch name dobara check karo.

```powershell
git branch --show-current
git commit -m "docs: add Windows setup steps to README"
git push -u origin HEAD
git status -sb
```

Message actual change se match karo. Examples — `feat: add photo cropping`, `fix: keep selected variation after download`, `docs: explain setup`. Ek problem ke related changes saath rakho.

## 4. Pull request aur merge

Pull request (PR) mein GitHub do branches ka difference dikhata hai. Review ke baad merge se changes target branch mein aate hain.

1. [Is project ka comparison kholo](https://github.com/Akash-reach99/imageRecognition/compare/main...preview/vercel) ya **Pull requests → New pull request** choose karo.
2. **Base = main** jahan code jana hai. **Compare = preview/vercel** jahan se code aayega. Naye project mein compare apni feature branch rakho.
3. **Commits** aur **Files changed** dekho. Extra files, personal data aur secrets check karo. Linked automation check karo, kyunki merge se doosre systems par action chal sakta hai.
4. **Create pull request** dabao. Title mein change aur description mein reason, tests aur pending issues likho.
5. Required checks aur reviews pass hone do. Conflict aaye toh pehle resolve aur retest karo.
6. Merge dropdown mein **Create a merge commit** choose karo. **Merge pull request → Confirm merge**. Is project ki reusable `preview/vercel` branch delete mat karo.

| Merge option | History mein kya hota hai |
|---|---|
| Create a merge commit | Original commits aur unki IDs preserve hoti hain. Ek merge commit bhi banta hai. |
| Squash and merge | Branch ka combined change ek naye commit mein aata hai. |
| Rebase and merge | Individual changes linear order mein aate hain aur commit IDs badalti hain. |

## 5. Merge verify karo

```powershell
git fetch origin
git log -1 --oneline origin/main
git log --oneline origin/main..origin/preview/vercel
```

Normal merge ke baad last command blank ho toh preview ke saare commits main mein hain. Agar naya kaam push ho chuka hai, toh woh list mein aayega. Local main update karne ke liye clean folder mein ye chalao.

```powershell
git switch main
git pull --ff-only origin main
git status -sb
```

### Hamare project mein graph zero kyun tha?

30 December 2026 ke **5** aur 1 January 2027 ke **12** commits `preview/vercel` par the. GitHub par push ho chuke the, lekin default branch mein tab tak nahi aaye the. Ek settings commit aur add hua. [PR #1](https://github.com/Akash-reach99/imageRecognition/pull/1) se 18 commits ka normal merge hua. [Merge commit c66e047](https://github.com/Akash-reach99/imageRecognition/commit/c66e047a12444f29cf06493b85d579fa65c74d8c) alag bana.

**Contribution count kaise check karein**

- Apni profile mein sahi year select karo. Commit ki author date dekho. December aur January alag years mein dikhte hain. Sab commits merge wale din dikhna zaroori nahi.
- Commit GitHub par kholo aur author ke naam par click karo. Apni profile khulni chahiye. Local date aur email privately check karne ke liye `git log -1 --format="%aI %ae" COMMIT_ID` chalao.
- Commit credit ke liye normally standalone repo ki default branch ya `gh-pages` mein commit hona chahiye. Fork ke commits ke liye upstream merge check karo.
- Private repo ka aggregate count dikhana ho toh profile mein **Contribution settings → Private contributions** check karo.
- Eligible changes ko graph mein aane mein **24 hours** tak lag sakte hain. PR aur review activity bhi count ho sakti hai. Graph ka total aur commit count alag ho sakte hain.

## 6. Common problems

| Kya dikha | Agla safe step |
|---|---|
| `not a git repository` | Project folder kholo. Existing repo ke andar dobara init karne ki zarurat nahi. |
| `remote origin already exists` | `git remote get-url origin` privately check karo. Sahi hai toh add step skip karo. |
| Push rejected ya fast-forward failed | `git fetch origin` ke baad `git log --oneline --left-right HEAD...origin/main` se main compare karo. Push reject ho toh apni remote branch bhi compare karo. Force push mat karo. |
| Main aur preview dono par changes hain | Clean preview branch par `git merge origin/main` karo. Conflicts ko editor mein review karo, resolved files stage karo, tests run karo aur `git merge --continue` chalao agar merge pending hai. Cancel karne ke liye pending merge mein `git merge --abort` use karo. |
| Merge button disabled hai | Required reviews, checks aur repository rules dekho. |
| .env pehle se tracked hai | .gitignore purani history nahi mitata. Agar key push hui thi toh use turant revoke ya rotate karo. `git rm --cached -- .env` se tracking hatao, diff review karo aur fix commit karo. [GitHub leak guide](https://docs.github.com/en/code-security/tutorials/remediate-leaked-secrets/remediating-a-leaked-secret) follow karo. |

**Official references** — [Commit email](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/setting-your-commit-email-address) · [Merge settings](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/configuring-commit-merging-for-pull-requests) · [Merge a PR](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/merging-a-pull-request) · [Missing contributions](https://docs.github.com/en/account-and-profile/how-tos/contribution-settings/troubleshooting-missing-contributions)
