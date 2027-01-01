# Security

## Report a problem

Please don't open a public issue. Use **Security → Report a vulnerability** on this repository's GitHub page; only the maintainer sees it. Say what somebody could do, and how to repeat it. Leave out real cookies and account names.

Satchel is made in spare time, so an answer can take some days. Only the newest version gets fixes.

## If you posted your cookies somewhere

Deleting the post isn't enough. Log out of that session on the platform, or change the password, which ends all of them.

## What Satchel protects

- Sessions are plain files on your device: in the app's private storage on Android, in `~/.local/share/satchel/data` on Linux, and in `%LOCALAPPDATA%\Satchel\data` on Windows. They are sent only to the platform they belong to.
- Its server listens only on 127.0.0.1 and answers only its own window, which holds a key that is new for each launch.
- It loads media only from the platforms' own hosts.
- Updates of gallery-dl come from PyPI and are checked against the checksum given there. On Windows, a new Satchel comes from this repository's releases and is checked against the checksum that GitHub lists.

Another program that runs as you on a computer can read your files, these included. Satchel can't prevent that.
