# Sharing checklist

## What to send, depending on who asks
| They ask for | Send |
|---|---|
| "Show me the project" | GitHub link + 2-3 screenshots (Results page, pin map, report opened in Excel) |
| "Can I run it?" | GitHub link; they follow the README (Colab or VS Code) |
| "Send the files" | `LBC_share.zip` made by `scripts/make_share_zip.py` |
| "What is real and what is assumed?" | `docs/ASSUMPTIONS_REGISTER.xlsx` and the "Data and trust" section of the README |

## Before you upload to GitHub
1. Run `scripts/make_share_zip.py` (inside your project folder). It lists what goes in and warns about anything suspicious.
2. Open the README and replace `<YOUR-REPO-URL>` and the author line.
3. Make sure there are no passwords, keys or `.env` files (the script checks).
4. Run the tests one file at a time and write the real results somewhere (a `PROGRESS.md` or the README). Do not write "all tests pass" unless you ran them.
5. Decide the pandas version: `requirements.txt` pins pandas 3.0.5 / numpy 2.5.3, but your Colab runs used pandas 2.2.3. Make them match, then test again.
6. Take screenshots of the dashboard and put them in a `screenshots/` folder.

## Upload to GitHub (first time)
1. Create an empty repository on github.com (no README, no .gitignore).
2. In the project folder:
```
git init
git add .
git commit -m "Load Board Configurator: standalone backend and dashboard"
git branch -M main
git remote add origin <YOUR-REPO-URL>
git push -u origin main
```
(Alternative for beginners: unzip `LBC_share.zip`, then on the repository page choose Add file > Upload files and drag the folder contents in.)

## Say this when you present
- It answers: does the device fit the tester, how many sites, which pin goes where, what are the risks.
- Card capacities are assumptions, the past boards and installed inventory are synthetic. Real specs and a real pin list are the next input.
- Integration with the bigger platform comes after approval.
