# EcomSphere — Databricks training code

One folder for each session. Each folder has the finished code and the lesson document:

```
s17/  code/  doc/
s18/  code/
s19/  code/  doc/
...
```

- `sNN/code` is the project as it stands at the end of session NN. It is a complete, runnable copy.
- `sNN/doc` is the lesson document for that session.
- New sessions are added to this repository as they are taught.

## Get the code (once)

1. Clone the repository:

   ```bash
   git clone https://github.com/tg117official/ecomsphere-databricks.git
   cd ecomsphere-databricks
   ```

## Create your own private repository (once)

You push your work to your own private GitHub repository, never to this one.

1. In GitHub, select **+** (top right) → **New repository**.
2. Enter the name `ecomsphere-databricks`, select **Private**, and leave **Add a README file**, **.gitignore**, and **license** off. Select **Create repository**.
3. In the folder you cloned, add it as a second remote named `mine`. Replace `<your-user>` first:

   ```bash
   git remote add mine https://github.com/<your-user>/ecomsphere-databricks.git
   ```

4. Push `main` to it:

   ```bash
   git push mine main
   ```

`origin` is this course repository: you only pull from it. `mine` is yours: you push to it and run workflows in it.

## Get new sessions

1. Make sure you are on `main`, then update it:

   ```bash
   git switch main
   git pull
   ```

## Work on a session

This repository is read-only for students. Only the trainer adds content.

1. Do not work on `main`. Start each session on your own branch, for example `git switch -c s23-work`.
2. The session document tells you which folder to copy first. For example, Session 23 starts with a copy of `s22/code`.
3. Your own changes stay on your branch, so `git pull` on `main` never clashes with them.
4. Sessions that use GitHub Actions run in your private repository (`mine`). You push to `mine`, never to this repository.

## Checks

The `S19 CI` workflow runs the unit tests of every session folder when its code changes.
