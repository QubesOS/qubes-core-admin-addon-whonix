import unittest

import qubes.exc
import qubes.vm.adminvm
import qubes.vm.templatevm

import qubeswhonix


class FakeFeatures(dict):
    def check_with_template(self, name, default=None):
        return self.get(name, default)


class FakeVM:
    def __init__(self, name):
        self.name = name
        self.features = FakeFeatures()
        self.tags = set()


class FakeTemplateVM(qubes.vm.templatevm.TemplateVM):
    def __init__(self, features=None, tags=None):
        self.name = "fedora-42-xfce"
        self.features = FakeFeatures(features or {})
        self.tags = set(tags or ())
        self.default_dispvm = None


class FakeApp:
    def __init__(self, *domains):
        self.domains = {key: vm for vm in domains for key in (vm.name, vm)}


class TC_QubesWhonix(unittest.TestCase):
    def setUp(self):
        self.ext = qubeswhonix.QubesWhonixExtension()

    def test_000_protected_tags_and_features(self):
        admin = qubes.vm.adminvm.AdminVM()
        for event in (
            "admin-permission:admin.vm.tag.Set",
            "admin-permission:admin.vm.tag.Remove",
        ):
            for tag in qubeswhonix.PROTECTED_TAGS:
                with self.subTest(event=event, tag=tag):
                    with self.assertRaises(qubes.exc.PermissionDenied):
                        self.ext.on_tag_set_or_remove("vm", event, tag)
                    self.ext.on_tag_set_or_remove(admin, event, tag)
            self.ext.on_tag_set_or_remove("vm", event, "work")
        for event in (
            "admin-permission:admin.vm.feature.Set",
            "admin-permission:admin.vm.feature.Remove",
        ):
            for feature in qubeswhonix.PROTECTED_FEATURES:
                with self.subTest(event=event, feature=feature):
                    with self.assertRaises(qubes.exc.PermissionDenied):
                        self.ext.on_feature_set_or_remove("vm", event, feature)
                    self.ext.on_feature_set_or_remove(admin, event, feature)
            self.ext.on_feature_set_or_remove("vm", event, "qrexec")

    def test_001_set_ws_dispvm_guards_template(self):
        for whonix_ws, expected in ((None, "default-dvm"), (True, "ws-dvm")):
            default_dvm = FakeVM("default-dvm")
            template = FakeTemplateVM({"whonix-ws": whonix_ws})
            template.default_dispvm = default_dvm
            ws_dvm = FakeVM("ws-dvm")
            ws_dvm.default_dispvm = default_dvm
            ws_dvm.template_for_dispvms = True
            ws_dvm.template = template
            self.ext.set_ws_dispvm(
                FakeApp(default_dvm, template, ws_dvm), ws_dvm
            )
            self.assertEqual(template.default_dispvm.name, expected)

    def test_002_features_request_only_initial_setup(self):
        # qvm-template-postprocess sets qrexec before running PostInstall.
        created = FakeTemplateVM({"qrexec": "1"}, tags={"created-by-dom0"})
        self.ext.on_features_request(
            created, "features-request", {"whonix-gw": "1", "whonix-ws": "1"}
        )
        self.assertTrue(created.features["whonix-gw"])
        self.assertTrue(created.features["whonix-ws"])
        self.assertEqual(created.tags, {"created-by-dom0", "whonix-updatevm"})

        initialized = FakeTemplateVM(
            {"qrexec": "1", "os-distribution": "fedora"},
            tags={"created-by-dom0"},
        )
        self.ext.on_features_request(
            initialized, "features-request", {"whonix-ws": "1"}
        )
        self.assertNotIn("whonix-ws", initialized.features)
        self.assertEqual(initialized.tags, {"created-by-dom0"})

        restored = FakeTemplateVM(tags={"created-by-disp1234"})
        self.ext.on_features_request(
            restored, "features-request", {"whonix-gw": "1", "whonix-ws": "1"}
        )
        self.assertEqual(restored.features, {})
        self.assertEqual(restored.tags, {"created-by-disp1234"})

        restoring = FakeTemplateVM(
            tags={"created-by-dom0", "backup-restore-in-progress"}
        )
        self.ext.on_features_request(
            restoring, "features-request", {"whonix-ws": "1"}
        )
        self.assertEqual(restoring.features, {})

        restored_tag = FakeTemplateVM(
            tags={"created-by-dom0", "restored-from-backup-at-2026-12-27"}
        )
        self.ext.on_features_request(
            restored_tag, "features-request", {"whonix-ws": "1"}
        )
        self.assertEqual(restored_tag.features, {})

        not_one = FakeTemplateVM(tags={"created-by-dom0"})
        self.ext.on_features_request(
            not_one, "features-request", {"whonix-gw": "0", "whonix-ws": ""}
        )
        self.assertEqual(not_one.features, {})
        self.assertEqual(not_one.tags, {"created-by-dom0"})
