from core.actions import SetBlock, SetIni, WriteFile, XfconfSet
from core.backup_manager import BackupError, BackupManager
from core.engine import Engine, Plan
from core.restore_manager import RestoreManager
from core.xfconf import XfValue

from tests.fakes import EnvTestCase


class BackupRestoreTests(EnvTestCase):
    def setUp(self):
        super().setUp()
        self.backups = BackupManager(self.env.data_dir / "backups")
        self.engine = Engine(self.env, self.backups)
        self.restore = RestoreManager(self.env, self.backups)
        self.zshrc = self.home / ".zshrc"
        self.zshrc.write_text("export PATH=$PATH:/opt\n", encoding="utf-8")
        self.ini = self.home / ".config/qterminal.org/qterminal.ini"

    def theme_plan(self, theme: str, scheme: str) -> Plan:
        return Plan(f"aplicar {theme}", "teste").add(
            XfconfSet("Aparência", "Tema GTK", "xsettings", "/Net/ThemeName", XfValue.of("string", theme)),
            XfconfSet("Cursor", "Tamanho", "xsettings", "/Gtk/CursorThemeSize", XfValue.of("int", 32)),
            SetBlock("Prompt", "zsh", self.zshrc, "PROMPT", "hash", f"PROMPT='{theme}'"),
            SetIni("Terminal", "Esquema", self.ini, "General", "colorScheme", scheme),
            WriteFile("Menu", "Avatar", self.home / ".face", theme.encode()),
        )

    def test_apply_creates_backup_and_verifies(self):
        report = self.engine.apply(self.theme_plan("Hive", "HiveScheme"))
        self.assertTrue(report.ok, report.error)
        self.assertEqual(self.xfconf.get("xsettings", "/Net/ThemeName"), ["Hive"])
        self.assertIn("export PATH", self.zshrc.read_text(encoding="utf-8"))
        backup = self.backups.get(report.backup.id)
        self.assertEqual(backup.status, "ok")
        self.assertEqual(set(backup.components), {"Aparência", "Cursor", "Prompt", "Terminal", "Menu"})

    def test_restore_last_and_original(self):
        self.engine.apply(self.theme_plan("Hive", "A"))
        self.engine.apply(self.theme_plan("Yellow", "B"))
        self.assertEqual(self.xfconf.get("xsettings", "/Net/ThemeName"), ["Yellow"])

        # último backup = estado antes do Yellow
        report = self.restore.restore(self.restore.source("last"))
        self.assertTrue(report.ok)
        self.assertEqual(self.xfconf.get("xsettings", "/Net/ThemeName"), ["Hive"])
        self.assertIn("PROMPT='Hive'", self.zshrc.read_text(encoding="utf-8"))
        self.assertEqual((self.home / ".face").read_bytes(), b"Hive")

        # originais = antes da primeira personalização
        report = self.restore.restore(self.restore.source("original"))
        self.assertTrue(report.ok)
        self.assertEqual(self.xfconf.get("xsettings", "/Net/ThemeName"), ["Kali-Dark"])
        self.assertIsNone(self.xfconf.get("xsettings", "/Gtk/CursorThemeSize"))  # não existia
        self.assertEqual(self.zshrc.read_text(encoding="utf-8"), "export PATH=$PATH:/opt\n")
        self.assertFalse(self.ini.exists())  # arquivo criado pelo programa é removido
        self.assertFalse((self.home / ".face").exists())

    def test_restore_creates_safety_backup(self):
        self.engine.apply(self.theme_plan("Hive", "A"))
        report = self.restore.restore(self.restore.source("original"))
        self.assertIsNotNone(report.safety_backup)
        # restaurar o backup de segurança desfaz a restauração
        self.restore.restore(self.backups.get(report.safety_backup.id))
        self.assertEqual(self.xfconf.get("xsettings", "/Net/ThemeName"), ["Hive"])

    def test_user_edits_outside_block_survive_restore(self):
        self.engine.apply(self.theme_plan("Hive", "A"))
        with open(self.zshrc, "a", encoding="utf-8") as handle:
            handle.write("alias ll='ls -la'\n")
        self.restore.restore(self.restore.source("original"))
        text = self.zshrc.read_text(encoding="utf-8")
        self.assertIn("alias ll='ls -la'", text)
        self.assertNotIn("KTC:PROMPT", text)

    def test_failure_triggers_rollback(self):
        self.xfconf.fail_on.add("/Gtk/CursorThemeSize")
        report = self.engine.apply(self.theme_plan("Hive", "A"))
        self.assertFalse(report.ok)
        self.assertTrue(report.rolled_back)
        self.assertEqual(self.xfconf.get("xsettings", "/Net/ThemeName"), ["Kali-Dark"])
        self.assertEqual(self.backups.get(report.backup.id).status, "failed")
        self.assertIsNone(self.backups.latest())  # backups com falha não contam como "último"

    def test_originals_keep_first_state(self):
        self.engine.apply(self.theme_plan("Hive", "A"))
        self.engine.apply(self.theme_plan("Yellow", "B"))
        originals = self.backups.originals()
        record = next(r for r in originals.records if r["key"] == "xfconf:xsettings:/Net/ThemeName")
        self.assertEqual(record["state"]["values"], ["Kali-Dark"])

    def test_dry_run_changes_nothing(self):
        self.env.dry_run = True
        report = self.engine.apply(self.theme_plan("Hive", "A"))
        self.assertTrue(report.dry_run)
        self.assertEqual(self.xfconf.get("xsettings", "/Net/ThemeName"), ["Kali-Dark"])
        self.assertEqual(self.backups.list(), [])

    def test_paths_outside_home_are_refused(self):
        plan = Plan("ruim").add(WriteFile("X", "fora", self.home.parent / "outside.txt", b"x"))
        with self.assertRaises(Exception):
            self.engine.apply(plan)

    def test_invalid_backup_id(self):
        with self.assertRaises(BackupError):
            self.backups.get("../../etc")
        with self.assertRaises(BackupError):
            self.restore.source("original")

    def test_history_and_prune(self):
        for i in range(3):
            self.engine.apply(self.theme_plan(f"T{i}", "A"))
        self.assertTrue(any(e["event"] == "apply" for e in self.backups.history()))
        removed = self.backups.prune(1)
        self.assertEqual(len(removed), 2)
        self.assertIsNotNone(self.backups.originals())
