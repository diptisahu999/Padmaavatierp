# -*- coding: utf-8 -*-
{
    'name': 'Padmaavati Reports & Master Details',
    'version': '19.0.1.0.0',
    'category': 'Sales/Reporting',
    'summary': 'Quotation, Sales Order, Party Master, and Item Master (with Photos) Reports with PDF & Excel Export',
    'author': 'Padmaavati Engineers LLP',
    'depends': [
        'sale_management',
        'sale_stock',
        'account',
        'contacts',
        'padmaavati_sales',
    ],
    'data': [
        'security/ir.model.access.csv',
        'report/ir_actions_report.xml',
        'report/quotation_report_template.xml',
        'report/sale_order_report_template.xml',
        'report/party_master_template.xml',
        'report/item_master_template.xml',
        'views/res_partner_views.xml',
        'views/product_views.xml',
        'views/sale_order_views.xml',
        'views/report_wizard_views.xml',
        'views/menu_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'padmaavati_reports/static/src/css/sale_order_products_dropdown.css',
            'padmaavati_reports/static/src/xml/sale_order_products_dropdown.xml',
            'padmaavati_reports/static/src/js/sale_order_products_dropdown.js',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
