#!/bin/bash
# THROWAWAY (R201 of ROADMAP-6.44): install the published 6.37.0, use it, then install the 6.38.0
# rehearsal package over it, and look at what the user is left with. Findings only, nothing is
# published. Usage: linux.sh deb|tar|mixed OLD_DIR NEW_DIR
set -uo pipefail
scenario=$1 old=$(realpath "$2") new=$(realpath "$3")
V_OLD=6.37.0 V_NEW=6.38.0
U=walker
H=/home/$U
src=$PWD
fails=0
say() { printf '\n=== %s\n' "$*"; }
ok() { echo "R201-OK: $*"; }
bad() { echo "R201-FINDING: $*"; echo "::warning::$*"; fails=$((fails + 1)); }
as_user() { sudo -u "$U" env -i HOME="$H" USER="$U" LOGNAME="$U" SHELL=/bin/bash LANG=C.UTF-8 PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin XDG_RUNTIME_DIR=/tmp/xdg-$U QT_QPA_PLATFORM=offscreen bash -lc "$*"; }
ini=$H/.config/harness-design-studio/Workbench.ini

# a user as Ubuntu makes one: the stock .profile and .bashrc of base-files (the runner's /etc/skel
# holds tool folders of the runner image)
sudo mkdir -p /tmp/skel-empty
sudo useradd -m -k /tmp/skel-empty -s /bin/bash "$U"
# the PATH part of Ubuntu's stock /etc/skel/.profile (bash package), word for word
sudo tee "$H/.profile" > /dev/null <<'PROFILE'
# set PATH so it includes user's private bin if it exists
if [ -d "$HOME/bin" ] ; then
    PATH="$HOME/bin:$PATH"
fi

# set PATH so it includes user's private bin if it exists
if [ -d "$HOME/.local/bin" ] ; then
    PATH="$HOME/.local/bin:$PATH"
fi
PROFILE
sudo cp /usr/share/base-files/dot.bashrc "$H/.bashrc"
sudo chown "$U:$U" "$H/.profile" "$H/.bashrc"
sudo chmod 755 "$H"
sudo install -d -o "$U" -m 700 /tmp/xdg-$U
sudo -u "$U" mkdir -p "$H/work"
sudo cp -r "$src/src/hds/examples/." "$H/work/"
sudo chown -R "$U:$U" "$H/work"

gui_open() { # gui_open PROGRAM FILE: start the Workbench on FILE for 25 s, offscreen
  as_user "timeout 25 '$1' '$2' > /tmp/gui-\$\$.log 2>&1; echo exit=\$? ; tail -5 /tmp/gui-\$\$.log" || true
}

seed() { # seed GUI CLI: what a 6.37.0 user leaves behind
  say "seed with $V_OLD: open a harness in the Workbench, save a team standard"
  gui_open "$1" "$H/work/power_lead.yml"
  if [ -f "$ini" ]; then ok "settings file written by $V_OLD"; cat "$ini"; else bad "$V_OLD wrote no settings file $ini"; fi
  as_user "'$2' standard save TEAM --config '$H/work/project/config' --version 1 --description 'R201 walk'"
  as_user "'$2' standard list"
  sudo -u "$U" mkdir -p "$H/.config/harness-design-studio/unsaved"
  sudo cp "$H/work/signal_pair.yml" "$H/.config/harness-design-studio/unsaved/untitled-20261226-040000-1.yml.autosave"
  sudo chown -R "$U:$U" "$H/.config"
  (cd "$H/.config/harness-design-studio" && sudo find . -type f -exec sha256sum {} + | sort -k2) > /tmp/settings-before.txt
}

after() { # after GUI CLI: the user data is there and 6.38.0 reads it
  say "user data after the update"
  (cd "$H/.config/harness-design-studio" && sudo find . -type f -exec sha256sum {} + | sort -k2) > /tmp/settings-after.txt
  if diff /tmp/settings-before.txt /tmp/settings-after.txt; then ok "settings folder byte-equal after the update"; else bad "settings folder changed by the update"; fi
  v=$(as_user "'$2' --version" 2>&1 | tail -1); echo "version: $v"
  case "$v" in *"$V_NEW"*) ok "the command says $V_NEW" ;; *) bad "the command '$2' says '$v', not $V_NEW" ;; esac
  out=$(as_user "'$2' standard list" 2>&1); echo "$out"
  case "$out" in *TEAM*) ok "$V_NEW lists the team standard saved by $V_OLD" ;; *) bad "$V_NEW does not list the team standard TEAM saved by $V_OLD" ;; esac
  gui_open "$1" "$H/work/signal_pair.yml"
  cat "$ini"
  if grep -q signal_pair "$ini" && grep -q power_lead "$ini"; then ok "$V_NEW kept the recent file of $V_OLD and added its own"; else bad "recent files after $V_NEW: the $V_OLD entry is gone"; fi
}

start_old_gui() { # start_old_gui PROGRAM: the old Workbench, left running (offscreen)
  # the whole sudo call in the background, as the foreground start of seed() that runs fine
  ( as_user "timeout 300 '$1' '$H/work/power_lead.yml' > /tmp/old-gui.log 2>&1; echo exit=\$? >> /tmp/old-gui.log" ) &
  echo started
  sleep 12
  oldpid=$(pgrep -u "$U" -f "$1" | head -1); echo "old Workbench pid: ${oldpid:-none}"
  sleep 10
  if [ -n "${oldpid:-}" ] && kill -0 "$oldpid" 2>/dev/null; then echo "control: the old Workbench still runs 22 s after its start"; else echo "control: the old Workbench ended by itself"; cat /tmp/old-gui.log; oldpid=""; fi
}
check_old_gui() { # check_old_gui WHAT
  sleep 5
  if [ -z "${oldpid:-}" ]; then echo "not judged: the old Workbench did not stay up in this runner before $1"
  elif kill -0 "$oldpid" 2>/dev/null; then ok "the running $V_OLD Workbench kept running during $1"
  else
    echo "--- its output:"; cat /tmp/old-gui.log | grep -v propagateSizeHints | tail -30
    bad "the running $V_OLD Workbench ended during $1"
  fi
  sudo pkill -u "$U" -f harness-design-studio || true; sleep 2
}

frozen_check() { # frozen_check HDS WIREVIZ NAME
  say "release_check --frozen on the updated install ($3)"
  if QT_QPA_PLATFORM=offscreen python3 tools/release_check.py --frozen --version "$V_NEW" --work "$RUNNER_TEMP/w-$3" --hds "$1" --wireviz "$2" > "$RUNNER_TEMP/rc-$3.log" 2>&1; then
    ok "release_check $3: $(tail -1 "$RUNNER_TEMP/rc-$3.log")"
  else
    tail -30 "$RUNNER_TEMP/rc-$3.log"; bad "release_check --frozen fails on the updated $3 install"
  fi
}

case $scenario in
deb)
  say "apt install ./$V_OLD.deb"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$old/harness-design-studio_${V_OLD}_amd64.deb" > /tmp/apt-old.log 2>&1 || { tail -20 /tmp/apt-old.log; bad "apt install of $V_OLD failed"; }
  dpkg -s harness-design-studio | grep -E '^(Status|Version)'
  seed /usr/bin/harness-design-studio-gui /usr/bin/harness-design-studio
  sudo find /opt/harness-design-studio | sort > /tmp/tree-old.txt
  say "start the $V_OLD Workbench, leave it running"
  start_old_gui /usr/bin/harness-design-studio-gui
  say "apt install ./$V_NEW.deb over it (the documented way)"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$new/harness-design-studio_${V_NEW}_amd64.deb" 2>&1 | tee /tmp/apt-new.log | grep -Ei "upgrad|unpack|setting up|warn|error|E:" || true
  dpkg -s harness-design-studio | grep -E '^(Status|Version)'
  dpkg -s harness-design-studio | grep -q "^Version: $V_NEW" && ok "dpkg says $V_NEW" || bad "dpkg does not say $V_NEW after the update"
  check_old_gui "the .deb update"
  grep -q "Unpacking harness-design-studio ($V_NEW) over ($V_OLD)" /tmp/apt-new.log && ok "apt shows it as an update over $V_OLD" || bad "apt did not show 'over ($V_OLD)'"
  say "files of the program that no package owns (left from $V_OLD)"
  sudo find /opt/harness-design-studio | sort > /tmp/tree-new.txt
  dpkg -L harness-design-studio | grep '^/opt/harness-design-studio' | sort > /tmp/owned.txt
  extra=$(comm -23 /tmp/tree-new.txt /tmp/owned.txt)
  if [ -z "$extra" ]; then ok "every file in /opt/harness-design-studio belongs to the $V_NEW package ($(wc -l < /tmp/tree-new.txt) entries; $V_OLD had $(wc -l < /tmp/tree-old.txt))"; else echo "$extra" | head -40; bad "files in /opt/harness-design-studio that the $V_NEW package does not own"; fi
  echo "gone since $V_OLD: $(comm -23 /tmp/tree-old.txt /tmp/tree-new.txt | wc -l); new: $(comm -13 /tmp/tree-old.txt /tmp/tree-new.txt | wc -l)"
  for c in harness-design-studio harness-design-studio-gui hds hds-gui wireviz; do readlink -f /usr/bin/$c; done
  ls -l /usr/share/doc/harness-design-studio/ 2>/dev/null; dpkg -L harness-design-studio | grep -c '\.pdf$' | sed 's/^/PDF files in the package: /'
  after /usr/bin/harness-design-studio-gui /usr/bin/harness-design-studio
  frozen_check /usr/bin/harness-design-studio /usr/bin/wireviz deb
  say "apt install of $V_OLD over $V_NEW (a step back)"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$old/harness-design-studio_${V_OLD}_amd64.deb" 2>&1 | tail -6
  dpkg -s harness-design-studio | grep -E '^Version'
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$new/harness-design-studio_${V_NEW}_amd64.deb" > /dev/null 2>&1
  say "apt remove, then apt purge"
  sudo DEBIAN_FRONTEND=noninteractive apt-get remove -y harness-design-studio 2>&1 | tee /tmp/rm.log | tail -4
  if grep "not empty" /tmp/rm.log | grep -v "directory '/opt' not empty"; then bad "apt remove left files after an update"; fi
  for d in /opt/harness-design-studio /usr/bin/harness-design-studio /usr/share/doc/harness-design-studio /usr/share/applications/harness-design-studio.desktop; do
    [ -e "$d" ] && bad "$d is still there after apt remove of an updated install"
  done
  sudo DEBIAN_FRONTEND=noninteractive apt-get purge -y harness-design-studio 2>&1 | tail -2
  echo "user settings after purge:"; sudo find "$H/.config/harness-design-studio" | sort
  ;;
tar)
  mkdir -p /tmp/t-old /tmp/t-new
  tar xzf "$old/harness-design-studio-$V_OLD-linux-x86_64.tar.gz" -C /tmp/t-old
  tar xzf "$new/harness-design-studio-$V_NEW-linux-x86_64.tar.gz" -C /tmp/t-new
  sudo chown -R "$U:$U" /tmp/t-old /tmp/t-new
  say "install.sh of $V_OLD"
  as_user "sh /tmp/t-old/harness-design-studio-$V_OLD/install.sh"
  seed "$H/.local/bin/harness-design-studio-gui" "$H/.local/bin/harness-design-studio"
  say "install.sh of $V_NEW while the $V_OLD Workbench runs"
  start_old_gui "$H/.local/bin/harness-design-studio-gui"
  as_user "sh /tmp/t-new/harness-design-studio-$V_NEW/install.sh"; echo "install.sh exit $?"
  check_old_gui "install.sh"
  say "the install folder is exactly the $V_NEW folder"
  (cd "$H/.local/opt/harness-design-studio" && sudo find . | sort) > /tmp/inst.txt
  (cd "/tmp/t-new/harness-design-studio-$V_NEW" && find . | sort) > /tmp/pkg.txt
  if diff /tmp/pkg.txt /tmp/inst.txt > /tmp/inst.diff; then ok "install folder = $V_NEW folder ($(wc -l < /tmp/inst.txt) entries), nothing of $V_OLD left"; else head -30 /tmp/inst.diff; bad "install folder differs from the $V_NEW folder after install.sh over $V_OLD"; fi
  ls -ld "$H/.local/opt/"*; for c in harness-design-studio harness-design-studio-gui hds hds-gui wireviz; do sudo readlink "$H/.local/bin/$c"; done
  grep ^Exec "$H/.local/share/applications/harness-design-studio.desktop"
  after "$H/.local/bin/harness-design-studio-gui" "$H/.local/bin/harness-design-studio"
  frozen_check "$H/.local/bin/harness-design-studio" "$H/.local/bin/wireviz" tar
  say "uninstall.sh of the updated install"
  as_user "sh '$H/.local/opt/harness-design-studio/uninstall.sh'"
  echo "left in the home folder (outside work/):"; sudo find "$H" -path "$H/work" -prune -o \( -type f -o -type l \) -print | grep -v -E '/\.(bash|profile|sudo|cache)' | sort
  ;;
mixed)
  mkdir -p /tmp/t-old && tar xzf "$old/harness-design-studio-$V_OLD-linux-x86_64.tar.gz" -C /tmp/t-old && sudo chown -R "$U:$U" /tmp/t-old
  say "a user installed the $V_OLD .tar.gz with install.sh; then the $V_NEW .deb comes (IT, or the user with sudo)"
  as_user "sh /tmp/t-old/harness-design-studio-$V_OLD/install.sh"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$new/harness-design-studio_${V_NEW}_amd64.deb" > /tmp/apt.log 2>&1 || { tail /tmp/apt.log; bad "apt install failed"; }
  dpkg -s harness-design-studio | grep -E '^Version'
  say "what the user starts in a new terminal (login shell) and from the menu"
  as_user 'echo "PATH=$PATH"; command -v harness-design-studio hds; harness-design-studio --version; hds --version' 2>&1
  v=$(as_user 'hds --version' 2>&1 | tail -1)
  case "$v" in *"$V_NEW"*) ok "hds in a new terminal is $V_NEW" ;; *) bad "after installing the $V_NEW .deb, hds in a new terminal still runs '$v' (the .tar.gz install in ~/.local/bin comes first on the PATH)" ;; esac
  ls -l "$H/.local/share/applications/" /usr/share/applications/harness-design-studio.desktop
  grep ^Exec "$H/.local/share/applications/harness-design-studio.desktop" /usr/share/applications/harness-design-studio.desktop
  if [ -f "$H/.local/share/applications/harness-design-studio.desktop" ]; then
    bad "the menu entry 'Harness Design Studio' still starts the $V_OLD .tar.gz install: ~/.local/share/applications/harness-design-studio.desktop has the same desktop id as the .deb entry and hides it"
  fi
  say "and the other way round: the user runs install.sh of $V_NEW, the $V_OLD .deb stays"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --allow-downgrades "$old/harness-design-studio_${V_OLD}_amd64.deb" > /dev/null 2>&1
  mkdir -p /tmp/t-new && tar xzf "$new/harness-design-studio-$V_NEW-linux-x86_64.tar.gz" -C /tmp/t-new && sudo chown -R "$U:$U" /tmp/t-new
  as_user "sh /tmp/t-new/harness-design-studio-$V_NEW/install.sh" > /dev/null
  as_user 'hds --version; /usr/bin/hds --version' 2>&1
  ;;
esac
say "R201 $scenario: $fails finding(s)"
exit 0
