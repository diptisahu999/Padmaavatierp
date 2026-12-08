# -*- coding: utf-8 -*-
{
    'name': 'Custom User Rights',
    'version': '19.0.1.0.0',
    'category': 'Administration',
    'summary': 'Modular per-user custom access rights starting with Access App',
    'author': 'Techvizor',
    'depends': [
        'base',
    ],
    'data': [
        'security/access_app_groups.xml',
        'security/ir.model.access.csv',
        'views/menu_access_app_views.xml',
        'views/res_users_custom_rights_base_views.xml',
        'views/res_users_access_app_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
