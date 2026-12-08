# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)

APPS_MENU_XMLIDS = (
    'base.menu_management',
    'base.menu_apps',
    'base.menu_module_tree',
)


def post_init_hook(env):
    """Grant Access App to existing system admins and restrict Apps menus to group_access_app."""
    apps_group = env.ref('custom_rights.group_access_app', raise_if_not_found=False)
    system_group = env.ref('base.group_system', raise_if_not_found=False)
    if not apps_group:
        return

    if system_group and system_group.user_ids:
        apps_group.sudo().write({
            'user_ids': [(4, user.id) for user in system_group.user_ids],
        })
        _logger.info(
            'Granted custom_rights.group_access_app to %d system user(s).',
            len(system_group.user_ids),
        )

    for xml_id in APPS_MENU_XMLIDS:
        menu = env.ref(xml_id, raise_if_not_found=False)
        if menu:
            menu.sudo().write({'group_ids': [(6, 0, [apps_group.id])]})


def uninstall_hook(env):
    """Restore standard Apps menu group visibility on module uninstall."""
    system_group = env.ref('base.group_system', raise_if_not_found=False)
    root_menu = env.ref('base.menu_management', raise_if_not_found=False)
    if root_menu:
        root_menu.sudo().write({
            'group_ids': [(6, 0, [system_group.id])] if system_group else [(5, 0, 0)],
        })

    for xml_id in ('base.menu_apps', 'base.menu_module_tree'):
        menu = env.ref(xml_id, raise_if_not_found=False)
        if menu:
            menu.sudo().write({'group_ids': [(5, 0, 0)]})
