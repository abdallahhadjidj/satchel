# make install   create .venv with everything the shared code and its tests need
# make test      run the tests and the linter
# make preview   open the pages in a browser, without an app
# make desktop   run the Linux app
# make desktop-install     add the Linux app to the app menu (it keeps running from this folder)
# make desktop-uninstall   take it out again; cookies and history stay
# make apk       build the signed Android app

ANDROID ?= $(HOME)/Android

.PHONY: install test preview desktop desktop-install desktop-uninstall apk

install:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements-dev.txt

test:
	.venv/bin/python -m pytest -q
	.venv/bin/ruff check src tests tools desktop

preview:
	.venv/bin/python tools/preview.py

# System packages supply GTK and WebKit; -s keeps out whatever is in ~/.local.
desktop/.venv: requirements.txt
	/usr/bin/python3 -m venv --system-site-packages desktop/.venv
	desktop/.venv/bin/python -s -m pip install -q -r requirements.txt
	touch desktop/.venv

desktop: desktop/.venv
	desktop/.venv/bin/python -s desktop/satchel_desktop.py

APPS := $(HOME)/.local/share/applications
ICONS := $(HOME)/.local/share/icons/hicolor
APP := io.github.abdallahhadjidj.Satchel
SIZES := 48 128 256

# Menus that are already running keep a list of icons, so tell them to look again.
define refresh
	@-update-desktop-database -q "$(APPS)" 2>/dev/null
	@-touch "$(ICONS)"; gtk-update-icon-cache -qtf "$(ICONS)" 2>/dev/null
	@-kbuildsycoca6 2>/dev/null
	@-dbus-send --session --type=signal /KIconLoader org.kde.KIconLoader.iconChanged int32:0 2>/dev/null
endef

desktop-install: desktop/.venv
	install -Dm644 src/satchel/static/img/favicon.svg "$(ICONS)/scalable/apps/$(APP).svg"
	for size in $(SIZES); do install -Dm644 desktop/icons/app/$$size.png "$(ICONS)/$${size}x$${size}/apps/$(APP).png"; done
	mkdir -p "$(APPS)"
	sed 's|@DIR@|$(CURDIR)|g' desktop/$(APP).desktop.in > "$(APPS)/$(APP).desktop"
	$(refresh)
	@echo "Satchel is in the app menu."

desktop-uninstall:
	rm -f "$(APPS)/$(APP).desktop" "$(ICONS)/scalable/apps/$(APP).svg" $(foreach size,$(SIZES),"$(ICONS)/$(size)x$(size)/apps/$(APP).png")
	$(refresh)

apk:
	cd android && JAVA_HOME=$(ANDROID)/jdk ANDROID_HOME=$(ANDROID)/Sdk ./gradlew assembleRelease
	@echo android/app/build/outputs/apk/release/app-release.apk
