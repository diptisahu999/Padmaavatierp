# -*- coding: utf-8 -*-
from odoo import models, fields, api


class ResPartner(models.Model):
    _inherit = 'res.partner'

    mobile = fields.Char(
        string='Mobile',
        tracking=True,
        help='Mobile phone number of the contact/party',
    )
    party_billing_address = fields.Char(
        string='Billing Address',
        compute='_compute_party_master_fields',
    )
    party_shipping_address = fields.Char(
        string='Shipping Address',
        compute='_compute_party_master_fields',
    )
    party_contact_person = fields.Char(
        string='Contact Person',
        compute='_compute_party_master_fields',
    )
    party_state_code = fields.Char(
        string='State Code',
        compute='_compute_party_master_fields',
    )

    def _format_party_address(self, partner):
        parts = [
            partner.street,
            partner.street2,
            partner.city,
            partner.state_id.name if partner.state_id else None,
            partner.zip,
        ]
        return ', '.join([p for p in parts if p]) or '-'

    @api.depends(
        'name',
        'is_company',
        'street',
        'street2',
        'city',
        'zip',
        'state_id',
        'state_id.code',
        'child_ids',
        'child_ids.type',
        'child_ids.name',
        'child_ids.street',
        'child_ids.street2',
        'child_ids.city',
        'child_ids.zip',
        'child_ids.state_id',
    )
    def _compute_party_master_fields(self):
        for p in self:
            invoice_child = p.child_ids.filtered(lambda c: c.type == 'invoice')[:1]
            delivery_child = p.child_ids.filtered(lambda c: c.type == 'delivery')[:1]
            contact_child = p.child_ids.filtered(lambda c: c.type == 'contact')[:1]

            billing_partner = invoice_child or p
            shipping_partner = delivery_child or p
            p.party_billing_address = p._format_party_address(billing_partner)
            p.party_shipping_address = p._format_party_address(shipping_partner)
            p.party_contact_person = (
                contact_child.name if contact_child else (p.name if not p.is_company else '-')
            )
            if p.state_id:
                tin = p.state_id.l10n_in_tin if 'l10n_in_tin' in p.state_id._fields else False
                p.party_state_code = tin or p.state_id.code or '-'
            else:
                p.party_state_code = '-'

    @api.model
    def _get_party_product_ids(
        self,
        partner=None,
        party_type='all',
        sale_states=None,
        include_purchase=True,
        include_invoices=True,
    ):
        """Return (product_ids, template_ids) linked to a party via sales and/or purchases."""
        product_ids = set()
        template_ids = set()

        if party_type in ('all', 'customer'):
            sale_domain = [('product_id', '!=', False), ('display_type', '=', False)]
            if partner:
                sale_domain.append(('order_id.partner_id', 'child_of', partner.id))
            if sale_states:
                sale_domain.append(('order_id.state', 'in', sale_states))
            else:
                sale_domain.append(('order_id.state', '!=', 'cancel'))
            so_lines = self.env['sale.order.line'].search(sale_domain)
            product_ids.update(so_lines.mapped('product_id').ids)
            template_ids.update(so_lines.mapped('product_id.product_tmpl_id').ids)

            if include_invoices:
                inv_domain = [
                    ('product_id', '!=', False),
                    ('display_type', '=', 'product'),
                    ('move_id.move_type', 'in', ('out_invoice', 'out_refund')),
                    ('move_id.state', '!=', 'cancel'),
                ]
                if partner:
                    inv_domain.append(('move_id.partner_id', 'child_of', partner.id))
                inv_lines = self.env['account.move.line'].search(inv_domain)
                product_ids.update(inv_lines.mapped('product_id').ids)
                template_ids.update(inv_lines.mapped('product_id.product_tmpl_id').ids)

        if include_purchase and party_type in ('all', 'supplier'):
            if 'purchase.order.line' in self.env:
                po_domain = [
                    ('product_id', '!=', False),
                    ('display_type', '=', False),
                    ('order_id.state', '!=', 'cancel'),
                ]
                if partner:
                    po_domain.append(('order_id.partner_id', 'child_of', partner.id))
                po_lines = self.env['purchase.order.line'].search(po_domain)
                product_ids.update(po_lines.mapped('product_id').ids)
                template_ids.update(po_lines.mapped('product_id.product_tmpl_id').ids)

            if include_invoices:
                bill_domain = [
                    ('product_id', '!=', False),
                    ('display_type', '=', 'product'),
                    ('move_id.move_type', 'in', ('in_invoice', 'in_refund')),
                    ('move_id.state', '!=', 'cancel'),
                ]
                if partner:
                    bill_domain.append(('move_id.partner_id', 'child_of', partner.id))
                bill_lines = self.env['account.move.line'].search(bill_domain)
                product_ids.update(bill_lines.mapped('product_id').ids)
                template_ids.update(bill_lines.mapped('product_id.product_tmpl_id').ids)

            sup_domain = [('product_tmpl_id', '!=', False)]
            if partner:
                sup_domain.append(('partner_id', 'child_of', partner.id))
            sup_infos = self.env['product.supplierinfo'].search(sup_domain)
            template_ids.update(sup_infos.mapped('product_tmpl_id').ids)
            for si in sup_infos:
                if si.product_id:
                    product_ids.add(si.product_id.id)
                elif si.product_tmpl_id:
                    product_ids.update(si.product_tmpl_id.product_variant_ids.ids)

        return list(product_ids), list(template_ids)

    @api.model
    def _get_item_party_ids(self, product_tmpl=None, categ=None):
        """Return commercial partner IDs linked to an item or category via sales/purchases."""
        partner_ids = set()

        def _add_partners(partners):
            for p in partners:
                if p:
                    partner_ids.add(p.commercial_partner_id.id or p.id)

        sale_domain = [('product_id', '!=', False), ('display_type', '=', False), ('order_id.state', '!=', 'cancel')]
        inv_domain = [
            ('product_id', '!=', False),
            ('display_type', '=', 'product'),
            ('move_id.move_type', 'in', ('out_invoice', 'out_refund', 'in_invoice', 'in_refund')),
            ('move_id.state', '!=', 'cancel'),
        ]
        po_domain = [('product_id', '!=', False), ('display_type', '=', False), ('order_id.state', '!=', 'cancel')]
        sup_domain = [('product_tmpl_id', '!=', False)]

        if product_tmpl:
            sale_domain.append(('product_id.product_tmpl_id', '=', product_tmpl.id))
            inv_domain.append(('product_id.product_tmpl_id', '=', product_tmpl.id))
            po_domain.append(('product_id.product_tmpl_id', '=', product_tmpl.id))
            sup_domain.append(('product_tmpl_id', '=', product_tmpl.id))
        elif categ:
            sale_domain.append(('product_id.categ_id', 'child_of', categ.id))
            inv_domain.append(('product_id.categ_id', 'child_of', categ.id))
            po_domain.append(('product_id.categ_id', 'child_of', categ.id))
            sup_domain.append(('product_tmpl_id.categ_id', 'child_of', categ.id))

        _add_partners(self.env['sale.order.line'].search(sale_domain).mapped('order_id.partner_id'))
        _add_partners(self.env['account.move.line'].search(inv_domain).mapped('move_id.partner_id'))
        if 'purchase.order.line' in self.env:
            _add_partners(self.env['purchase.order.line'].search(po_domain).mapped('order_id.partner_id'))
        _add_partners(self.env['product.supplierinfo'].search(sup_domain).mapped('partner_id'))

        return list(partner_ids)
