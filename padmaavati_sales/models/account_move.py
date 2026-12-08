# -*- coding: utf-8 -*-
import os
import base64
from odoo import models, fields, api
from .sale_order import format_inr, amount_to_indian_words


class AccountMove(models.Model):
    _inherit = 'account.move'

    lr_no = fields.Char(
        string='LR No.',
        copy=False,
        help='Lorry Receipt (LR) / Consignment / Tracking Number',
    )
    lr_date = fields.Date(
        string='LR Date',
        copy=False,
        help='Date of LR document',
    )
    terms_of_delivery = fields.Char(
        string='Terms of Delivery',
        copy=False,
        default='Ex-Works / Door Delivery',
        help='Terms of delivery e.g. Ex-Works / Door Delivery',
    )
    payment_terms_note = fields.Char(
        string='Payment Terms Note',
        default='100% Advance',
        copy=False,
        help='Payment terms note shown in details box (e.g. 100% Advance)',
    )
    cash_discount_percent = fields.Float(
        string='Cash Discount (%)',
        default=0.0,
        digits=(5, 2),
        help='Cash discount percentage applied after trade discount',
    )
    cash_discount_amount = fields.Monetary(
        string='Cash Discount (Rs.)',
        compute='_compute_cash_discount_amount',
        store=True,
        readonly=False,
        help='Cash discount amount',
    )
    freight_amount = fields.Monetary(
        string='Freight Amount',
        default=0.0,
        help='Freight / Shipping charges',
    )
    freight_tax_rate = fields.Float(
        string='Freight GST (%)',
        default=18.0,
        digits=(5, 2),
        help='Applicable GST rate on freight charges',
    )

    # Optional per-invoice bank details override (dynamic - no static dummy defaults)
    bank_name = fields.Char(string='Bank Name', copy=False)
    bank_account_name = fields.Char(string='A/c Name', copy=False)
    bank_account_no = fields.Char(string='A/c No.', copy=False)
    bank_ifsc = fields.Char(string='IFSC Code', copy=False)
    bank_branch = fields.Char(string='Branch', copy=False)

    @api.depends('invoice_line_ids.price_unit', 'invoice_line_ids.quantity', 'invoice_line_ids.discount', 'cash_discount_percent')
    def _compute_cash_discount_amount(self):
        for move in self:
            net_val = sum(
                (line.quantity or 0.0) * (line.price_unit or 0.0) * (1.0 - (line.discount or 0.0) / 100.0)
                for line in move.invoice_line_ids if line.display_type == 'product'
            )
            if move.cash_discount_percent:
                move.cash_discount_amount = round(net_val * (move.cash_discount_percent / 100.0), 2)
            else:
                if not move.cash_discount_amount:
                    move.cash_discount_amount = 0.0

    def _get_report_bank_details(self):
        """Return dynamic bank details from invoice override, partner_bank_id, or company bank accounts."""
        self.ensure_one()
        if (self.bank_name or self.bank_account_no) and self.bank_account_no != '1234567890123':
            return {
                'bank_name': self.bank_name or '',
                'account_name': self.bank_account_name or self.company_id.name or '',
                'account_no': self.bank_account_no or '',
                'ifsc': self.bank_ifsc or '',
                'branch': self.bank_branch or '',
            }
        bank_acc = self.partner_bank_id or (self.company_id.partner_id.bank_ids[:1])
        if bank_acc:
            b = bank_acc[0]
            return {
                'bank_name': b.bank_id.name or '',
                'account_name': b.acc_holder_name or self.company_id.name or '',
                'account_no': b.acc_number or '',
                'ifsc': b.bank_id.bic or '',
                'branch': b.bank_id.city or b.bank_id.street or '',
            }
        return None

    def _get_report_gross_amount(self):
        self.ensure_one()
        return sum(
            (line.quantity or 0.0) * (line.price_unit or 0.0)
            for line in self.invoice_line_ids if line.display_type == 'product'
        )

    def _get_report_trade_discount_amount(self):
        self.ensure_one()
        return sum(
            (line.quantity or 0.0) * (line.price_unit or 0.0) * ((line.discount or 0.0) / 100.0)
            for line in self.invoice_line_ids if line.display_type == 'product'
        )

    def _get_report_net_after_trade_discount(self):
        self.ensure_one()
        return self._get_report_gross_amount() - self._get_report_trade_discount_amount()

    def _is_interstate_invoice(self):
        self.ensure_one()
        company_state = self.company_id.state_id
        shipping = self.partner_shipping_id if hasattr(self, 'partner_shipping_id') and self.partner_shipping_id else self.partner_id
        partner_state = shipping.state_id or self.partner_id.state_id
        applied_taxes = self.invoice_line_ids.filtered(lambda l: l.display_type == 'product').mapped('tax_ids')
        if any('IGST' in (t.name or '').upper() for t in applied_taxes):
            return True
        if company_state and partner_state and company_state != partner_state:
            return True
        return False

    def _get_report_gst_summary(self):
        self.ensure_one()
        is_interstate = self._is_interstate_invoice()
        product_lines = self.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
        total_net = self._get_report_net_after_trade_discount()
        cash_disc = self.cash_discount_amount or 0.0
        freight = self.freight_amount or 0.0
        freight_tax_rate = self.freight_tax_rate or 0.0

        groups = {}
        for line in product_lines:
            hsn = line.hsn_code or line.product_id.hsn_code or '-'
            rate = line._get_line_tax_rate()
            key = (hsn, rate)
            if key not in groups:
                groups[key] = {
                    'hsn_code': hsn,
                    'tax_rate': rate,
                    'line_net': 0.0,
                    'taxable_value': 0.0,
                }
            gross = (line.quantity or 0.0) * (line.price_unit or 0.0)
            net_line = gross * (1.0 - (line.discount or 0.0) / 100.0)
            groups[key]['line_net'] += net_line

        group_list = list(groups.values())
        for g in group_list:
            if total_net > 0:
                fraction = g['line_net'] / total_net
                g['taxable_value'] = round(g['line_net'] - (cash_disc * fraction), 2)
            else:
                g['taxable_value'] = round(g['line_net'], 2)

        if freight > 0:
            if group_list:
                matched_g = next((g for g in group_list if abs(g['tax_rate'] - freight_tax_rate) < 0.01), group_list[0])
                matched_g['taxable_value'] = round(matched_g['taxable_value'] + freight, 2)
            else:
                group_list.append({
                    'hsn_code': '996511',
                    'tax_rate': freight_tax_rate,
                    'line_net': freight,
                    'taxable_value': freight,
                })

        total_taxable = 0.0
        total_cgst = 0.0
        total_sgst = 0.0
        total_igst = 0.0
        total_tax = 0.0
        summary_rows = []

        for g in group_list:
            taxable = g['taxable_value']
            rate = g['tax_rate']
            total_taxable += taxable

            if is_interstate:
                igst_amt = round(taxable * (rate / 100.0), 2)
                row_tax = igst_amt
                total_igst += igst_amt
                summary_rows.append({
                    'hsn_code': g['hsn_code'],
                    'taxable_value': taxable,
                    'taxable_value_fmt': format_inr(taxable),
                    'igst_rate': f"{rate:g}%",
                    'igst_amount': igst_amt,
                    'igst_amount_fmt': format_inr(igst_amt),
                    'total_tax': row_tax,
                    'total_tax_fmt': format_inr(row_tax),
                })
            else:
                half_rate = rate / 2.0
                row_tax = round(taxable * (rate / 100.0), 2)
                cgst_amt = round(row_tax / 2.0, 2)
                sgst_amt = round(row_tax - cgst_amt, 2)
                total_cgst += cgst_amt
                total_sgst += sgst_amt
                summary_rows.append({
                    'hsn_code': g['hsn_code'],
                    'taxable_value': taxable,
                    'taxable_value_fmt': format_inr(taxable),
                    'cgst_rate': f"{half_rate:g}%",
                    'cgst_amount': cgst_amt,
                    'cgst_amount_fmt': format_inr(cgst_amt),
                    'sgst_rate': f"{half_rate:g}%",
                    'sgst_amount': sgst_amt,
                    'sgst_amount_fmt': format_inr(sgst_amt),
                    'total_tax': row_tax,
                    'total_tax_fmt': format_inr(row_tax),
                })
            total_tax += row_tax

        grand_total = round(total_taxable + total_tax, 2)

        return {
            'is_interstate': is_interstate,
            'rows': summary_rows,
            'total_taxable': total_taxable,
            'total_taxable_fmt': format_inr(total_taxable),
            'total_cgst': total_cgst,
            'total_cgst_fmt': format_inr(total_cgst),
            'total_sgst': total_sgst,
            'total_sgst_fmt': format_inr(total_sgst),
            'total_igst': total_igst,
            'total_igst_fmt': format_inr(total_igst),
            'total_tax': total_tax,
            'total_tax_fmt': format_inr(total_tax),
            'grand_total': grand_total,
            'grand_total_fmt': format_inr(grand_total),
        }

    def _get_report_amount_in_words(self):
        self.ensure_one()
        summary = self._get_report_gst_summary()
        return amount_to_indian_words(summary['grand_total'])

    def _get_report_logo_src(self):
        self.ensure_one()
        if self.company_id.logo:
            logo_val = self.company_id.logo
            b64_str = logo_val.decode('utf-8') if isinstance(logo_val, bytes) else logo_val
            return f"data:image/png;base64,{b64_str}"

        static_logo = os.path.join(os.path.dirname(__file__), '..', 'static', 'src', 'img', 'logo.jpeg')
        if os.path.exists(static_logo):
            with open(static_logo, 'rb') as f:
                b64 = base64.b64encode(f.read()).decode('utf-8')
                return f"data:image/jpeg;base64,{b64}"

        fallback_logo = r"d:\Padmaavatierp\logo.jpeg"
        if os.path.exists(fallback_logo):
            with open(fallback_logo, 'rb') as f:
                b64 = base64.b64encode(f.read()).decode('utf-8')
                return f"data:image/jpeg;base64,{b64}"
        return ""

    def format_inr(self, val):
        return format_inr(val)


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    sap_code = fields.Char(
        string='SAP Code',
        related='product_id.sap_code',
        readonly=True,
        store=True,
        help='SAP Code from Product',
    )
    part_number = fields.Char(
        string='Part No.',
        related='product_id.part_number',
        readonly=True,
        store=True,
        help='Part Number from Product',
    )
    hsn_code = fields.Char(
        string='HSN Code',
        related='product_id.hsn_code',
        readonly=False,
        store=True,
        help='Harmonized System Nomenclature (HSN) Code for GST',
    )

    def _get_line_tax_rate(self):
        self.ensure_one()
        if self.tax_ids:
            return sum(self.tax_ids.mapped('amount'))
        return 0.0

    def _get_line_taxable_value(self):
        self.ensure_one()
        gross = (self.quantity or 0.0) * (self.price_unit or 0.0)
        net_after_trade = gross * (1.0 - (self.discount or 0.0) / 100.0)
        move = self.move_id
        if move.cash_discount_percent:
            return round(net_after_trade * (1.0 - (move.cash_discount_percent / 100.0)), 2)
        elif move.cash_discount_amount:
            total_net = move._get_report_net_after_trade_discount()
            if total_net > 0:
                fraction = net_after_trade / total_net
                return round(net_after_trade - (move.cash_discount_amount * fraction), 2)
        return round(net_after_trade, 2)

    def _get_line_total_with_tax(self):
        self.ensure_one()
        taxable = self._get_line_taxable_value()
        rate = self._get_line_tax_rate()
        return round(taxable * (1.0 + rate / 100.0), 2)

    def format_inr(self, val):
        return format_inr(val)
