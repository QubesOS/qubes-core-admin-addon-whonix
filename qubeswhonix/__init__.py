# -*- encoding: utf-8 -*-
#
# The Qubes OS Project, http://www.qubes-os.org
#
# Copyright (C) 2018 Marek Marczykowski-Górecki
#                               <marmarek@invisiblethingslab.com>
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program; if not, see <http://www.gnu.org/licenses/>.

"""qubes-core-admin extension for handling Whonix related settings"""

import qubes.exc
import qubes.ext
import qubes.vm
import qubes.vm.adminvm
import qubes.vm.qubesvm
import qubes.vm.templatevm

PROTECTED_TAGS = frozenset(
    (
        "anon-gateway",
        "sdwdate-gui-server",
        "anon-vm",
        "sdwdate-gui-client",
        "whonix-updatevm",
    )
)

PROTECTED_FEATURES = frozenset(("whonix-gw", "whonix-ws"))


class QubesWhonixExtension(qubes.ext.Extension):
    """qubes-core-admin extension for handling Whonix related settings"""

    @qubes.ext.handler(
        "admin-permission:admin.vm.tag.Set",
        "admin-permission:admin.vm.tag.Remove",
    )
    def on_tag_set_or_remove(self, vm, event, arg, **kwargs):
        """Forbid changing Whonix policy identity tags for non-AdminVM"""
        # pylint: disable=unused-argument
        if arg in PROTECTED_TAGS and not isinstance(
            vm, qubes.vm.adminvm.AdminVM
        ):
            raise qubes.exc.PermissionDenied(
                f"changing this tag is prohibited by {__name__}"
            )

    @qubes.ext.handler(
        "admin-permission:admin.vm.feature.Set",
        "admin-permission:admin.vm.feature.Remove",
    )
    def on_feature_set_or_remove(self, vm, event, arg, **kwargs):
        """Forbid changing Whonix template features for non-AdminVM"""
        # pylint: disable=unused-argument
        if arg in PROTECTED_FEATURES and not isinstance(
            vm, qubes.vm.adminvm.AdminVM
        ):
            raise qubes.exc.PermissionDenied(
                f"changing this feature is prohibited by {__name__}"
            )

    @staticmethod
    def set_ws_netvm(app, vm):
        """Set the default NetVM for a Whonix-Workstation qube."""
        if isinstance(vm, qubes.vm.templatevm.TemplateVM):
            return

        curr_netvm = getattr(vm, "netvm", None)

        if not curr_netvm:
            # If VM has no NetVM, assume user doesn't want one.
            netvm = None

        elif curr_netvm and curr_netvm.features.check_with_template(
            "whonix-gw", None
        ):
            # If VM's NetVM is a Gateway, use it.
            netvm = curr_netvm

        else:
            feature = vm.features.check_with_template("whonix-default-gw", None)
            if (
                feature
                and feature in app.domains
                and app.domains[feature].features.get("whonix-gw", None)
            ):
                # If any VM in template chain has the special feature, use it.
                netvm = feature
            else:
                # If all fails, use hardcoded name.
                # HARDCODED.
                netvm = "sys-whonix"

        if netvm is None:
            if getattr(vm, "netvm", None):
                vm.netvm = None
        elif netvm in app.domains:
            vm.netvm = netvm
        else:
            vm.log.error(
                "QubesWhonixExtension: netvm '%s' does not exist", netvm
            )
            vm.netvm = None

    @staticmethod
    def set_ws_dispvm(app, vm):
        """Set the default DispVM for a Whonix-Workstation qube."""

        def get_template_dispvm(
            template: qubes.vm.templatevm.TemplateVM,
        ) -> str:
            feature = vm.features.check_with_template(
                "whonix-default-dispvm", None
            )
            if (
                feature
                and feature in app.domains
                and app.domains[feature].features.get("whonix-ws", None)
            ):
                # If any VM in template chain has the special feature, use it.
                default_dispvm = feature
            elif (
                template is not None and (template.name + "-dvm") in app.domains
            ):
                # If we have a template, use it for assuming a name.
                default_dispvm = template.name + "-dvm"
            else:
                # If all fails, use hardcoded name.
                # HARDCODED.
                default_dispvm = "whonix-workstation-18-dvm"
            return default_dispvm

        def set_default_dispvm(vm, default_dispvm: str | None):
            if default_dispvm is None:
                if getattr(vm, "default_dispvm", None):
                    vm.default_dispvm = None
            elif default_dispvm in app.domains:
                vm.default_dispvm = default_dispvm
            else:
                vm.log.error(
                    "QubesWhonixExtension: default dispvm '%s' does not exist",
                    default_dispvm,
                )
                vm.default_dispvm = None

        if isinstance(vm, qubes.vm.templatevm.TemplateVM):
            default_dispvm = getattr(vm, "default_dispvm", None)
            if not default_dispvm:
                return
            if not default_dispvm.features.check_with_template(
                "whonix-ws", None
            ):
                set_default_dispvm(vm, get_template_dispvm(vm))
            return

        template_for_dispvms = getattr(vm, "template_for_dispvms", False)

        if template_for_dispvms and getattr(vm, "template", None):
            # If VM is a DVM and it's template has a DVM that is not a
            # Workstation, use itself for the template.
            template = qubes.vm.qubesvm.get_active_template(vm)
            template_default_dispvm = getattr(template, "default_dispvm", None)
            if (
                template_default_dispvm
                and template.features.get("whonix-ws", None)
                and not template_default_dispvm.features.check_with_template(
                    "whonix-ws"
                )
            ):
                template.default_dispvm = vm

        curr_default_dispvm = getattr(vm, "default_dispvm", None)

        if not curr_default_dispvm:
            # If VM has no default_dispvm, assume user doesn't want one.
            default_dispvm = None

        elif template_for_dispvms:
            # If VM is a Workstation DVM, use itself.
            default_dispvm = vm

        elif (
            curr_default_dispvm
            and curr_default_dispvm.features.check_with_template(
                "whonix-ws", None
            )
        ):
            # If VM's default_dispvm is Whonix, use it.
            default_dispvm = curr_default_dispvm

        else:
            # Standalones don't have a template, return thyself.
            template = qubes.vm.qubesvm.get_active_template(vm) or vm
            default_dispvm = get_template_dispvm(template)

        set_default_dispvm(vm, default_dispvm)

    @staticmethod
    def set_gw_dispvm(app, vm):
        """Set the default DispVM for a Whonix-Gateway qube to None if the
        current one is not a Whonix-Workstation."""
        # pylint: disable=unused-argument
        default_dispvm = getattr(vm, "default_dispvm", None)
        if not default_dispvm:
            return
        if not default_dispvm.features.check_with_template("whonix-ws", None):
            vm.default_dispvm = None

    def apply_tags_and_features(self, vm):
        """Apply the appropriate tags and features to Whonix-Gateway and
        Whonix-Workstation VMs."""
        if not isinstance(vm, qubes.vm.LocalVM):
            return

        if vm.features.check_with_template("kicksecure", None):
            return

        if vm.features.check_with_template("whonix-gw", None):
            vm.tags.add("anon-gateway")
            vm.tags.add("sdwdate-gui-server")
        else:
            vm.tags.discard("anon-gateway")
            vm.tags.discard("sdwdate-gui-server")

        if vm.features.check_with_template("whonix-ws", None):
            vm.tags.add("anon-vm")
            vm.tags.add("sdwdate-gui-client")
            if "gui-events-max-delay" not in vm.features:
                vm.features["gui-events-max-delay"] = 100
        else:
            vm.tags.discard("anon-vm")
            vm.tags.discard("sdwdate-gui-client")

    @qubes.ext.handler("domain-add", system=True)
    def on_domain_add(self, app, _event, vm, **_kwargs):
        """Handle new AppVM created on whonix-ws/whonix-gw template and
        adjust its default settings
        """
        if not isinstance(vm, qubes.vm.LocalVM):
            return

        self.apply_tags_and_features(vm)

        if vm.features.check_with_template("whonix-gw", None):
            self.set_gw_dispvm(app, vm)

        if vm.features.check_with_template("whonix-ws", None):
            # this is new VM based on whonix-ws, adjust its default settings
            self.set_ws_netvm(app, vm)
            self.set_ws_dispvm(app, vm)

    @qubes.ext.handler("domain-feature-set:whonix-ws")
    def on_whonix_ws_feature_set(
        self,
        vm,
        event,
        feature,
        value,
        oldvalue=None,
    ):
        """Set NetVM and DispVM appropriately on VMs that are newly set as a
        Whonix-Workstation VM
        """
        # pylint: disable=unused-argument,too-many-positional-arguments
        if not value:
            return
        self.set_ws_netvm(vm.app, vm)
        self.set_ws_dispvm(vm.app, vm)

    @qubes.ext.handler("domain-feature-set:whonix-gw")
    def on_whonix_gw_feature_set(
        self,
        vm,
        event,
        feature,
        value,
        oldvalue=None,
    ):
        """Set DispVM appropriately on VMs that are newly set as a
        Whonix-Gateway VM
        """
        # pylint: disable=unused-argument,too-many-positional-arguments
        if not value:
            return
        self.set_gw_dispvm(vm.app, vm)

    @qubes.ext.handler("features-request")
    def on_features_request(self, vm, _event, untrusted_features):
        """Handle whonix-ws/whonix-gw template advertising itself"""
        # Allow VM to advertise itself as whonix-ws. But do not allow to drop
        #  that info on its own
        if not isinstance(vm, qubes.vm.templatevm.TemplateVM):
            return
        if "created-by-dom0" not in vm.tags:
            return
        if any(
            tag == "backup-restore-in-progress"
            or tag.startswith("restored-from-backup-")
            for tag in vm.tags
        ):
            return
        # Accept Whonix features only while qubes.PostInstall is importing a
        # dom0-created template.  The qrexec feature is already set by then
        # (qvm-template-postprocess), so check the features PostInstall adds.
        if any(
            feature in vm.features
            for feature in ("os-distribution", "qubes-agent-version", "vmexec")
        ):
            return
        if untrusted_features.get("whonix-gw") == "1":
            vm.features["whonix-gw"] = True
            vm.tags.add("whonix-updatevm")
        if untrusted_features.get("whonix-ws") == "1":
            vm.features["whonix-ws"] = True
            vm.tags.add("whonix-updatevm")

    @qubes.ext.handler("domain-load")
    def on_domain_load(self, vm, _event):
        """Retroactively add tags to sys-whonix and anon-whonix. Also enable
        event buffering if it's not already enabled.
        """
        self.apply_tags_and_features(vm)

    @qubes.ext.handler(
        "property-set:template",
        "property-reset:active_template",
    )
    def on_property_set_template(
        self, vm, event, name, newvalue=None, oldvalue=None
    ):
        # pylint: disable=too-many-function-args
        # pylint: disable=too-many-positional-arguments,unused-argument
        """Add tags to AppVMs that become based upon Whonix."""
        self.apply_tags_and_features(vm)
