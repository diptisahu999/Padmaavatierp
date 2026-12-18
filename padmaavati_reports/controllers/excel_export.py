# -*- coding: utf-8 -*-
import base64
import io
from datetime import datetime
from odoo import http
from odoo.http import request

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.drawing.image import Image as XLImage
from PIL import Image as PILImage


class PadmaavatiExcelExport(http.Controller):

    def _xlsx_response(self, wb, filename):
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return request.make_response(
            buf.getvalue(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', f'attachment; filename="{filename}"'),
            ],
        )

    def _build_workbook(self, title, headers, rows, summary_pairs=None, totals_row=None, col_widths=None, image_col_idx=None):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = title[:31]

        thin = Side(border_style='thin', color='CBD5E1')
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        header_fill = PatternFill('solid', fgColor='173B5E')
        title_fill = PatternFill('solid', fgColor='A2C7DD')
        sub_fill = PatternFill('solid', fgColor='F1F5F9')
        total_fill = PatternFill('solid', fgColor='E2E8F0')

        ncols = len(headers)
        last_col = get_column_letter(ncols)

        # Title Banner
        ws.merge_cells(f'A1:{last_col}1')
        ws['A1'] = f'PADMAAVATI ENGINEERS LLP — {title}'
        ws['A1'].font = Font(name='Calibri', size=14, bold=True, color='173B5E')
        ws['A1'].fill = title_fill
        ws['A1'].alignment = Alignment(horizontal='left', vertical='center', indent=1)
        ws.row_dimensions[1].height = 28

        # Generated timestamp
        ws.merge_cells(f'A2:{last_col}2')
        ws['A2'] = f'Generated on: {datetime.now().strftime("%d-%b-%Y %I:%M %p")}'
        ws['A2'].font = Font(name='Calibri', size=9, italic=True, color='475569')
        ws.row_dimensions[2].height = 18

        row_idx = 3
        if summary_pairs:
            summary_str = '   |   '.join([f'{k}: {v}' for k, v in summary_pairs])
            ws.merge_cells(f'A{row_idx}:{last_col}{row_idx}')
            ws[f'A{row_idx}'] = summary_str
            ws[f'A{row_idx}'].font = Font(name='Calibri', size=10, bold=True, color='1E293B')
            ws[f'A{row_idx}'].fill = sub_fill
            ws[f'A{row_idx}'].alignment = Alignment(horizontal='left', vertical='center', indent=1)
            ws.row_dimensions[row_idx].height = 22
            row_idx += 1

        row_idx += 1  # blank spacer row

        # Table Headers
        for col_i, h in enumerate(headers, 1):
            cell = ws.cell(row=row_idx, column=col_i, value=h)
            cell.font = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            cell.border = border
        ws.row_dimensions[row_idx].height = 26
        row_idx += 1

        # Data Rows
        for r in rows:
            has_img = False
            for col_i, val in enumerate(r, 1):
                cell = ws.cell(row=row_idx, column=col_i)
                if image_col_idx and col_i == image_col_idx:
                    if val:
                        try:
                            raw = base64.b64decode(val)
                            pil_img = PILImage.open(io.BytesIO(raw)).convert('RGBA')
                            pil_img.thumbnail((56, 56))
                            img_io = io.BytesIO()
                            pil_img.save(img_io, format='PNG')
                            img_io.seek(0)
                            xl_img = XLImage(img_io)
                            xl_img.width = pil_img.width
                            xl_img.height = pil_img.height
                            ws.add_image(xl_img, f'{get_column_letter(col_i)}{row_idx}')
                            has_img = True
                        except Exception:
                            cell.value = ''
                    cell.border = border
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                else:
                    cell.value = val
                    cell.font = Font(name='Calibri', size=10)
                    cell.border = border
                    is_num = isinstance(val, (int, float))
                    cell.alignment = Alignment(
                        horizontal='right' if is_num and col_i > 1 else 'left',
                        vertical='center',
                        wrap_text=True,
                    )
            ws.row_dimensions[row_idx].height = 48 if has_img else 22
            row_idx += 1

        # Totals Row
        if totals_row:
            for col_i, val in enumerate(totals_row, 1):
                cell = ws.cell(row=row_idx, column=col_i, value=val)
                cell.font = Font(name='Calibri', size=10, bold=True, color='0F172A')
                cell.fill = total_fill
                cell.border = border
                is_num = isinstance(val, (int, float))
                cell.alignment = Alignment(horizontal='right' if is_num else 'left', vertical='center')
            ws.row_dimensions[row_idx].height = 24

        # Column Widths
        for col_i in range(1, ncols + 1):
            w = col_widths.get(col_i, 16) if col_widths else 16
            ws.column_dimensions[get_column_letter(col_i)].width = w

        return wb

    @http.route('/padmaavati_reports/excel/quotation/<int:wizard_id>', type='http', auth='user')
    def export_quotation_excel(self, wizard_id, **kwargs):
        wizard = request.env['padmaavati.quotation.report.wizard'].browse(wizard_id)
        if not wizard.exists():
            return request.not_found()
        data = wizard.get_report_data()
        s = data['summary']
        headers = [
            'Sr.', 'Quotation No.', 'Date', 'Valid Until', 'Party Name',
            'Status', 'Untaxed (Rs.)', 'Tax (Rs.)', 'Total Value (Rs.)',
            'Converted SO No.', 'SO Date', 'SO Value (Rs.)',
        ]
        rows = [
            [
                r['sr_no'], r['quotation_no'], r['date'], r['validity_date'], r['party'],
                r['status'], r['untaxed'], r['tax'], r['amount_fmt'],
                r['converted_so'], r['so_date'], r['so_value_fmt'],
            ]
            for r in data['rows']
        ]
        summary_pairs = [
            ('Total Quotations', f"{s['total_count']} (Rs. {s['total_value_fmt']})"),
            ('Pending', f"{s['pending_count']} (Rs. {s['pending_value_fmt']})"),
            ('Converted to SO', f"{s['converted_count']} (Rs. {s['converted_value_fmt']})"),
            ('Conversion Rate', f"{s['conversion_pct']}%"),
        ]
        totals_row = ['', 'TOTAL', '', '', '', '', '', '', s['total_value_fmt'], '', '', s['converted_value_fmt']]
        widths = {1: 6, 2: 15, 3: 13, 4: 13, 5: 28, 6: 20, 7: 15, 8: 13, 9: 16, 10: 16, 11: 13, 12: 16}
        wb = self._build_workbook('Quotation Report', headers, rows, summary_pairs, totals_row, widths)
        return self._xlsx_response(wb, f'Quotation_Report_{datetime.now().strftime("%Y%m%d")}.xlsx')

    @http.route('/padmaavati_reports/excel/sale_order/<int:wizard_id>', type='http', auth='user')
    def export_sale_order_excel(self, wizard_id, **kwargs):
        wizard = request.env['padmaavati.sale.order.report.wizard'].browse(wizard_id)
        if not wizard.exists():
            return request.not_found()
        data = wizard.get_report_data()
        s = data['summary']
        headers = [
            'Sr.', 'SO No.', 'Date', 'Party Name', 'Item Code', 'Item / Summary',
            'UoM', 'Order Qty', 'Delivered Qty', 'Balance Qty', 'Order Value (Rs.)', 'Status',
        ]
        rows = [
            [
                r['sr_no'], r['so_no'], r['date'], r['party'], r['item_code'], r['item_name'],
                r['uom'], r['order_qty'], r['delivered_qty'], r['balance_qty'], r['amount_fmt'], r['status'],
            ]
            for r in data['rows']
        ]
        summary_pairs = [
            ('Total Records', s['total_rows']),
            ('Pending Orders', s['pending_orders']),
            ('Completed Orders', s['completed_orders']),
            ('Order Qty', s['total_order_qty']),
            ('Delivered Qty', s['total_delivered_qty']),
            ('Balance Qty', s['total_balance_qty']),
            ('Total Value', f"Rs. {s['total_value_fmt']}"),
        ]
        totals_row = [
            '', 'TOTAL', '', '', '', '', '',
            s['total_order_qty'], s['total_delivered_qty'], s['total_balance_qty'], s['total_value_fmt'], '',
        ]
        widths = {1: 6, 2: 14, 3: 13, 4: 28, 5: 16, 6: 26, 7: 10, 8: 12, 9: 14, 10: 13, 11: 16, 12: 13}
        wb = self._build_workbook('Sales Order Report', headers, rows, summary_pairs, totals_row, widths)
        return self._xlsx_response(wb, f'Sales_Order_Report_{datetime.now().strftime("%Y%m%d")}.xlsx')

    @http.route('/padmaavati_reports/excel/party/<int:wizard_id>', type='http', auth='user')
    def export_party_excel(self, wizard_id, **kwargs):
        wizard = request.env['padmaavati.party.master.wizard'].browse(wizard_id)
        if not wizard.exists():
            return request.not_found()
        data = wizard.get_report_data()
        headers = [
            'Sr.', 'Party Name', 'GSTIN', 'Billing Address', 'Shipping Address',
            'Contact Person', 'Mobile No.', 'Phone No.', 'Email ID',
            'State', 'State Code', 'City', 'PIN Code',
        ]
        rows = [
            [
                r['sr_no'], r['name'], r['gstin'], r['billing_address'], r['shipping_address'],
                r['contact_person'], r['mobile'], r['phone'], r['email'],
                r['state'], r['state_code'], r['city'], r['zip'],
            ]
            for r in data['rows']
        ]
        widths = {1: 6, 2: 26, 3: 18, 4: 34, 5: 34, 6: 20, 7: 15, 8: 15, 9: 24, 10: 16, 11: 12, 12: 16, 13: 12}
        wb = self._build_workbook(
            'Party Master Report', headers, rows,
            summary_pairs=[('Total Parties', data['total_parties'])],
            col_widths=widths,
        )
        return self._xlsx_response(wb, f'Party_Master_Report_{datetime.now().strftime("%Y%m%d")}.xlsx')

    @http.route('/padmaavati_reports/excel/item/<int:wizard_id>', type='http', auth='user')
    def export_item_excel(self, wizard_id, **kwargs):
        wizard = request.env['padmaavati.item.master.wizard'].browse(wizard_id)
        if not wizard.exists():
            return request.not_found()
        data = wizard.get_report_data()
        include_photo = data['include_photo']

        if include_photo:
            headers = [
                'Sr.', 'Photo', 'Item Code / SAP', 'Part No.', 'Item Name',
                'Description', 'Item Group / Category', 'HSN Code', 'GST Rate', 'UoM', 'Sales Price (Rs.)',
            ]
            rows = [
                [
                    r['sr_no'], r['image_b64'], r['item_code'], r['part_number'], r['name'],
                    r['description'], r['category'], r['hsn_code'], r['gst_rate'], r['uom'], r['list_price_fmt'],
                ]
                for r in data['rows']
            ]
            widths = {1: 6, 2: 11, 3: 18, 4: 16, 5: 28, 6: 28, 7: 22, 8: 13, 9: 11, 10: 10, 11: 15}
            img_col = 2
        else:
            headers = [
                'Sr.', 'Item Code / SAP', 'Part No.', 'Item Name',
                'Description', 'Item Group / Category', 'HSN Code', 'GST Rate', 'UoM', 'Sales Price (Rs.)',
            ]
            rows = [
                [
                    r['sr_no'], r['item_code'], r['part_number'], r['name'],
                    r['description'], r['category'], r['hsn_code'], r['gst_rate'], r['uom'], r['list_price_fmt'],
                ]
                for r in data['rows']
            ]
            widths = {1: 6, 2: 18, 3: 16, 4: 28, 5: 28, 6: 22, 7: 13, 8: 11, 9: 10, 10: 15}
            img_col = None

        wb = self._build_workbook(
            'Item Master Report', headers, rows,
            summary_pairs=[('Total Items', data['total_items'])],
            col_widths=widths,
            image_col_idx=img_col,
        )
        return self._xlsx_response(wb, f'Item_Master_Report_{datetime.now().strftime("%Y%m%d")}.xlsx')
