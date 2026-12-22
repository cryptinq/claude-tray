# Claude Tray

**Vos limites d'utilisation de Claude (session 5h et semaine 7j) dans la zone de notification Linux.**

![Aperçu de Claude Tray](docs/preview.png)

*[English version](README.md)*

Claude Tray affiche deux indicateurs dans votre barre : un rond de progression avec `5h: x%` et un rond de progression avec `7j: x%`. Quand une limite atteint 100 %, son heure de reset remplace le pourcentage (`5h: ⛔ 14:20`). L'app lit les chiffres exacts que Claude Code reçoit d'Anthropic, sans scraping et sans clé d'API.

> Projet communautaire non officiel, sans lien avec Anthropic.

## Fonctionnalités

- **Deux indicateurs**, 5h et 7j. Chaque rond se remplit selon sa limite et passe du vert à l'orange puis au rouge (seuils réglables). Les ronds deviennent gris quand les données sont anciennes.
- **Heure de reset** affichée quand une limite est à 100 %. Une fois l'heure de reset passée, la limite repasse toute seule à 0 %.
- **Menu** avec les deux pourcentages, les dates de reset avec le temps restant et l'heure de la dernière mise à jour.
- **Notifications** quand une limite est presque atteinte (80 % par défaut), quand elle atteint 100 % (avec l'heure de reset) et quand une limite atteinte redevient disponible. Chacune n'est envoyée qu'une fois par période.
- **Fenêtre de configuration** : icônes avec texte ou icônes seules, limites à afficher, seuils de couleur et de notification, fichier de données, intervalles de mise à jour.
- **Léger** : le fichier est surveillé avec inotify, les images des ronds sont mises en cache et les mises à jour D-Bus ne partent que si le texte change.
- **Interface en français ou en anglais**, selon la langue du système.

## Fonctionnement

Claude Code envoie un JSON à la commande de sa [status line](https://docs.claude.com/en/docs/claude-code/statusline). Avec les offres Pro et Max, ce JSON contient `rate_limits.five_hour` et `rate_limits.seven_day`. Le script `statusline.sh` fourni les écrit dans `~/.claude/usage.json`, que Claude Tray surveille.

Le fichier n'est mis à jour que lorsque Claude Code tourne. Les chiffres apparaissent après la première réponse d'une session.

## Installation

En une ligne (clone dans un dossier temporaire, installe, puis supprime le clone) :

```bash
d=$(mktemp -d) && git clone -q --depth 1 https://github.com/cryptinq/claude-tray.git "$d/claude-tray" && "$d/claude-tray/install.sh" --cleanup
```

Pour garder une copie du dépôt :

```bash
git clone https://github.com/cryptinq/claude-tray.git
cd claude-tray
./install.sh
```

Vous pouvez aussi télécharger la [dernière release](https://github.com/cryptinq/claude-tray/releases/latest), l'extraire et lancer `./install.sh`.

L'installeur :

1. installe les dépendances manquantes avec `apt`, `dnf`, `pacman` ou `zypper` (il demande avant d'utiliser `sudo`) ;
2. sous GNOME, vérifie que l'extension AppIndicator est présente et propose de l'installer ;
3. copie l'app dans `~/.local/share/claude-tray` et ajoute le lanceur `claude-tray`, les entrées du menu Applications et le démarrage automatique ;
4. configure la status line de Claude Code, seulement si vous n'en avez pas déjà une (une sauvegarde de `settings.json` est conservée). Si vous avez déjà la vôtre, il n'y touche pas et affiche les deux lignes à ajouter à votre script ;
5. lance l'icône.

Options : `--no-start` installe sans lancer l'icône, `--yes` répond oui à toutes les questions, et `--cleanup` supprime le dossier téléchargé une fois l'installation terminée.

### Vous avez déjà votre propre status line ?

Ajoutez ces deux lignes au début de votre script pour qu'il alimente aussi Claude Tray, puis utilisez `$input` au lieu de relire l'entrée standard :

```bash
input=$(cat)
echo "$input" | CLAUDE_TRAY_QUIET=1 ~/.claude/claude-tray-statusline.sh
```

## Compatibilité

| Bureau | État |
|---|---|
| GNOME (Ubuntu, Zorin, Fedora…) | ✅ avec l'[extension AppIndicator](https://extensions.gnome.org/extension/615/appindicator-support/), déjà activée sur Ubuntu et Zorin. Testé sur Zorin OS 17 (GNOME 43, Wayland). |
| KDE Plasma | ⚠️ Les ronds fonctionnent. Plasma n'affiche pas les labels des indicateurs, donc le texte apparaît dans l'infobulle. |
| XFCE, MATE, Cinnamon, Budgie | Devrait fonctionner via leurs applets StatusNotifier ou indicateurs. L'affichage des labels dépend de l'applet. |

Seul GNOME (Zorin OS 17) a été testé pour l'instant. Les retours sur les autres bureaux sont les bienvenus.

## Utilisation

- **Configuration** : menu de l'icône puis *Configuration…*, l'application *Claude Tray Settings*, ou `claude-tray --settings`
- **Désinstallation** : `claude-tray --uninstall` (ajoutez `--purge` pour supprimer aussi la configuration)

## Dépannage

- **Aucune icône sous GNOME** : activez l'extension AppIndicator, puis déconnectez-vous et reconnectez-vous (Wayland).
- **Ronds sans texte** : le texte apparaît environ 3 secondes après les icônes. Certaines barres ignorent le label présent à l'enregistrement de l'icône, donc Claude Tray le renvoie une fois connecté.
- **`5h: ?` ou `~` devant le texte** : pas de données récentes. Lancez Claude Code et envoyez un message. Vérifiez que `~/.claude/usage.json` est mis à jour et que l'entrée `statusLine` de `~/.claude/settings.json` pointe vers le script.
- **Voir les erreurs** : `python3 ~/.local/share/claude-tray/claude_tray.py` dans un terminal.

## Licence

[MIT](LICENSE)
