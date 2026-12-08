# -*- coding: utf-8 -*-
import base64
import io
import logging
import os
import re
import xml.etree.ElementTree as ET
import zipfile

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

_XLSX_MAIN_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
_CONTROL_ESCAPE_RE = re.compile(r'_x[0-9a-fA-F]{4}_')
_CONTROL_CHAR_RE = re.compile(r'[\x00-\x1f\x7f]')
_COL_LETTERS_RE = re.compile(r'^([A-Z]+)')
_IN_PIN_RE = re.compile(r'(?<!\d)([1-9]\d{5})(?!\d)')
_GSTIN_RE = re.compile(r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$')

COUNTRY_ALIASES = {
    'sultanate of oman': 'Oman',
}

GST_TIN_TO_STATE_CODE = {
    '01': 'JK',
    '02': 'HP',
    '03': 'PB',
    '04': 'CH',
    '05': 'UK',
    '06': 'HR',
    '07': 'DL',
    '08': 'RJ',
    '09': 'UP',
    '10': 'BR',
    '11': 'SK',
    '12': 'AR',
    '13': 'NL',
    '14': 'MN',
    '15': 'MZ',
    '16': 'TR',
    '17': 'ML',
    '18': 'AS',
    '19': 'WB',
    '20': 'JH',
    '21': 'OR',
    '22': 'CT',
    '23': 'MP',
    '24': 'GJ',
    '26': 'DH',
    '27': 'MH',
    '29': 'KA',
    '30': 'GA',
    '31': 'LD',
    '32': 'KL',
    '33': 'TN',
    '34': 'PY',
    '35': 'AN',
    '36': 'TS',
    '37': 'AP',
    '38': 'LA',
}


def _clean_text(value):
    """Strip Tally XML control escapes, control characters, and redundant spaces."""
    if value is None:
        return ''
    text = str(value)
    text = _CONTROL_ESCAPE_RE.sub('', text)
    text = _CONTROL_CHAR_RE.sub(' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def _clean_address(address):
    """Normalize repeated commas and whitespace in Tally address strings."""
    text = _clean_text(address)
    text = re.sub(r'\s*,\s*', ', ', text)
    text = re.sub(r'(?:,\s*){2,}', ', ', text)
    return text.strip(' ,')


def _normalize_key(text):
    """Normalize state/country names for resilient matching."""
    cleaned = _clean_text(text).lower()
    cleaned = cleaned.replace('&', ' and ')
    return re.sub(r'\s+', ' ', cleaned).strip()


def _col_index_from_ref(cell_ref):
    """Convert Excel cell reference (e.g. 'C11') to 0-based column index."""
    match = _COL_LETTERS_RE.match(cell_ref or '')
    if not match:
        return 0
    idx = 0
    for ch in match.group(1):
        idx = idx * 26 + (ord(ch) - ord('A') + 1)
    return idx - 1


class TallyContactImportWizard(models.TransientModel):
    _name = 'padmaavati.tally.contact.import.wizard'
    _description = 'Import Tally Contacts Wizard'

    file_data = fields.Binary(
        string='Tally Excel File (.xlsx)',
        help='Upload a Tally Party GSTIN/UIN or Ledger Export (.xlsx) file.',
    )
    file_name = fields.Char(string='File Name')
    party_type = fields.Selection(
        [
            ('auto', 'Auto-detect from Excel (Debtors = Customer, Creditors = Vendor)'),
            ('customer', 'Customers (Sundry Debtors)'),
            ('vendor', 'Vendors (Sundry Creditors)'),
        ],
        string='Contact Type',
        default='auto',
        required=True,
    )
    update_existing = fields.Boolean(
        string='Update Existing Contacts',
        default=True,
        help='Update matching contacts (matched by exact Name) instead of skipping them.',
    )
    result_summary = fields.Text(string='Import Summary', readonly=True)

    @api.model
    def _parse_tally_xlsx(self, file_bytes):
        """Parse a Tally .xlsx workbook using built-in zipfile/ElementTree."""
        ns = {'m': _XLSX_MAIN_NS}
        with zipfile.ZipFile(io.BytesIO(file_bytes), 'r') as zf:
            shared_strings = []
            if 'xl/sharedStrings.xml' in zf.namelist():
                ss_root = ET.fromstring(zf.read('xl/sharedStrings.xml'))
                for si in ss_root.findall('m:si', ns):
                    t_el = si.find('m:t', ns)
                    if t_el is not None:
                        shared_strings.append(t_el.text or '')
                    else:
                        parts = [r_t.text or '' for r_t in si.findall('.//m:t', ns)]
                        shared_strings.append(''.join(parts))

            sheet_name = next(
                (n for n in sorted(zf.namelist()) if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')),
                None,
            )
            if not sheet_name:
                raise UserError(_('No worksheet found inside the uploaded .xlsx file.'))

            sheet_root = ET.fromstring(zf.read(sheet_name))
            raw_rows = []
            for row_el in sheet_root.findall('.//m:sheetData/m:row', ns):
                row_vals = {}
                for cell_el in row_el.findall('m:c', ns):
                    col_idx = _col_index_from_ref(cell_el.attrib.get('r'))
                    cell_type = cell_el.attrib.get('t')
                    v_el = cell_el.find('m:v', ns)
                    val = ''
                    if cell_type == 's' and v_el is not None and v_el.text is not None:
                        ss_idx = int(v_el.text)
                        val = shared_strings[ss_idx] if 0 <= ss_idx < len(shared_strings) else ''
                    elif cell_type == 'inlineStr':
                        is_t = cell_el.find('.//m:t', ns)
                        val = is_t.text if is_t is not None and is_t.text else ''
                    elif v_el is not None and v_el.text is not None:
                        val = v_el.text
                    row_vals[col_idx] = _clean_text(val)
                if any(row_vals.values()):
                    raw_rows.append(row_vals)

        detected_party_type = 'customer'
        header_idx = None
        col_map = {}
        for idx, row_vals in enumerate(raw_rows):
            joined = ' '.join(row_vals.values()).lower()
            if 'sundry creditor' in joined:
                detected_party_type = 'vendor'
            elif 'sundry debtor' in joined:
                detected_party_type = 'customer'

            normalized_cols = {c_idx: _normalize_key(val) for c_idx, val in row_vals.items()}
            if any(v in ('particulars', 'party name', 'name') for v in normalized_cols.values()):
                header_idx = idx
                for c_idx, h_name in normalized_cols.items():
                    if h_name in ('particulars', 'party name', 'name'):
                        col_map['name'] = c_idx
                    elif 'address' in h_name:
                        col_map['address'] = c_idx
                    elif h_name == 'state':
                        col_map['state'] = c_idx
                    elif h_name == 'country':
                        col_map['country'] = c_idx
                    elif 'registration' in h_name:
                        col_map['reg_type'] = c_idx
                    elif 'gstin' in h_name or h_name == 'vat':
                        col_map['gstin'] = c_idx
                break

        if header_idx is None or 'name' not in col_map:
            raise UserError(_('Could not locate a valid Tally party header row (Particulars / GSTIN/UIN).'))

        records = []
        for row_vals in raw_rows[header_idx + 1:]:
            name = row_vals.get(col_map['name'], '').strip()
            if not name or name.lower() in ('total', 'grand total'):
                continue
            records.append({
                'name': name,
                'address': row_vals.get(col_map.get('address'), ''),
                'state': row_vals.get(col_map.get('state'), ''),
                'country': row_vals.get(col_map.get('country'), ''),
                'reg_type': row_vals.get(col_map.get('reg_type'), ''),
                'gstin': row_vals.get(col_map.get('gstin'), ''),
            })
        return records, detected_party_type

    @api.model
    def _build_geo_caches(self):
        """Preload countries and states to avoid repeated ORM queries during import."""
        countries = self.env['res.country'].sudo().search([])
        country_by_name = {}
        country_by_code = {}
        for country in countries:
            country_by_name[_normalize_key(country.name)] = country
            if country.code:
                country_by_code[country.code.upper()] = country

        states = self.env['res.country.state'].sudo().search([])
        states_by_country = {}
        india_state_by_code = {}
        has_tin = 'l10n_in_tin' in self.env['res.country.state']._fields
        india_state_by_tin = {}
        for state in states:
            c_id = state.country_id.id
            states_by_country.setdefault(c_id, {})[_normalize_key(state.name)] = state
            if state.country_id.code == 'IN':
                if state.code:
                    india_state_by_code[state.code.upper()] = state
                if has_tin and state.l10n_in_tin:
                    india_state_by_tin[str(state.l10n_in_tin).zfill(2)] = state

        return {
            'country_by_name': country_by_name,
            'country_by_code': country_by_code,
            'states_by_country': states_by_country,
            'india_state_by_code': india_state_by_code,
            'india_state_by_tin': india_state_by_tin,
        }

    @api.model
    def _resolve_country_and_state(self, raw_country, raw_state, gstin, caches):
        """Resolve res.country and res.country.state from Tally labels and GSTIN TIN."""
        country_name = _clean_text(raw_country)
        if country_name.lower() in ('', 'not applicable', 'unknown'):
            country_name = ''
        country_name = COUNTRY_ALIASES.get(country_name.lower(), country_name)

        country = caches['country_by_name'].get(_normalize_key(country_name)) if country_name else None
        if not country and gstin and _GSTIN_RE.match(gstin):
            country = caches['country_by_code'].get('IN')

        state = None
        state_name = _clean_text(raw_state)
        if state_name.lower() in ('', 'not applicable', 'unknown'):
            state_name = ''

        if country and state_name:
            c_states = caches['states_by_country'].get(country.id, {})
            norm_state = _normalize_key(state_name)
            state = c_states.get(norm_state)
            if not state:
                for s_key, s_rec in c_states.items():
                    if norm_state in s_key or s_key in norm_state:
                        state = s_rec
                        break

        if not state and country and country.code == 'IN' and gstin and len(gstin) >= 2 and gstin[:2].isdigit():
            tin = gstin[:2]
            state = caches['india_state_by_tin'].get(tin)
            if not state:
                code = GST_TIN_TO_STATE_CODE.get(tin)
                if code:
                    state = caches['india_state_by_code'].get(code)

        return country, state

    @api.model
    def _map_gst_treatment(self, reg_type, vat, country, valid_treatments):
        """Map Tally Registration Type to Odoo l10n_in_gst_treatment selection value."""
        if not valid_treatments:
            return False

        reg_norm = _clean_text(reg_type).lower()
        if vat:
            if 'sez' in reg_norm and 'special_economic_zone' in valid_treatments:
                return 'special_economic_zone'
            if 'composition' in reg_norm and 'composition' in valid_treatments:
                return 'composition'
            if 'regular' in valid_treatments:
                return 'regular'

        if country and country.code != 'IN' and 'overseas' in valid_treatments:
            return 'overseas'
        if 'consumer' in reg_norm and 'consumer' in valid_treatments:
            return 'consumer'
        if 'unregistered' in valid_treatments:
            return 'unregistered'
        return False

    @api.model
    def _import_tally_xlsx_bytes(self, file_bytes, party_type='auto', update_existing=True):
        """Import contacts from Tally Excel bytes and return summary counts."""
        rows, detected_type = self._parse_tally_xlsx(file_bytes)
        effective_type = detected_type if party_type == 'auto' else party_type

        Partner = self.env['res.partner'].sudo()
        caches = self._build_geo_caches()
        has_customer_rank = 'customer_rank' in Partner._fields
        has_supplier_rank = 'supplier_rank' in Partner._fields
        has_gst_treatment = 'l10n_in_gst_treatment' in Partner._fields
        valid_treatments = set()
        if has_gst_treatment:
            selection = Partner._fields['l10n_in_gst_treatment']._description_selection(self.env)
            valid_treatments = {key for key, _label in selection}

        created = 0
        updated = 0
        skipped = 0
        warnings = []

        for row in rows:
            name = row['name']
            gstin = re.sub(r'\s+', '', row['gstin']).upper()
            country, state = self._resolve_country_and_state(row['country'], row['state'], gstin, caches)
            street = _clean_address(row['address'])

            pin_code = False
            if country and country.code == 'IN' and street:
                pin_matches = _IN_PIN_RE.findall(street)
                if pin_matches:
                    pin_code = pin_matches[-1]

            vals = {
                'name': name,
                'is_company': True,
                'company_type': 'company',
            }
            if street:
                vals['street'] = street
            if pin_code:
                vals['zip'] = pin_code
            if country:
                vals['country_id'] = country.id
            if state:
                vals['state_id'] = state.id
            if gstin:
                vals['vat'] = gstin

            treatment = self._map_gst_treatment(row['reg_type'], gstin, country, valid_treatments)
            if has_gst_treatment and treatment:
                vals['l10n_in_gst_treatment'] = treatment

            existing = Partner.search([('name', '=ilike', name), ('parent_id', '=', False)], limit=1)
            if existing and not update_existing:
                skipped += 1
                continue

            if effective_type == 'customer' and has_customer_rank:
                if not existing or existing.customer_rank < 1:
                    vals['customer_rank'] = 1
            elif effective_type == 'vendor' and has_supplier_rank:
                if not existing or existing.supplier_rank < 1:
                    vals['supplier_rank'] = 1

            try:
                with self.env.cr.savepoint():
                    if existing:
                        existing.write(vals)
                        updated += 1
                    else:
                        Partner.create(vals)
                        created += 1
            except ValidationError as exc:
                _logger.warning('Tally contact import validation fallback for %s (%s): %s', name, gstin, exc)
                warnings.append(f'{name}: {exc}')
                with self.env.cr.savepoint():
                    fallback_partner = Partner.with_context(no_vat_validation=True)
                    if existing:
                        existing.with_context(no_vat_validation=True).write(vals)
                        updated += 1
                    else:
                        fallback_partner.create(vals)
                        created += 1

        summary_lines = [
            f'Total rows processed: {len(rows)}',
            f'Created: {created}',
            f'Updated: {updated}',
            f'Skipped: {skipped}',
        ]
        if warnings:
            summary_lines.append(f'Warnings ({len(warnings)}): ' + '; '.join(warnings[:5]))

        summary = '\n'.join(summary_lines)
        _logger.info('Tally contact import finished -> %s', summary.replace('\n', ' | '))
        return {
            'total': len(rows),
            'created': created,
            'updated': updated,
            'skipped': skipped,
            'warnings': warnings,
            'summary': summary,
        }

    def action_import_contacts(self):
        """Import contacts from the uploaded .xlsx file (or bundled Tally file if none uploaded)."""
        self.ensure_one()
        if self.file_data:
            file_bytes = base64.b64decode(self.file_data)
        else:
            data_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'tally_contacts.xlsx')
            if not os.path.exists(data_path):
                raise UserError(_('Please upload a Tally .xlsx file to import.'))
            with open(data_path, 'rb') as fp:
                file_bytes = fp.read()

        result = self._import_tally_xlsx_bytes(
            file_bytes,
            party_type=self.party_type,
            update_existing=self.update_existing,
        )
        self.result_summary = result['summary']
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
