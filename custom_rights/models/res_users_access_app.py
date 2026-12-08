# -*- coding: utf-8 -*-
from odoo import models, fields, _

ACCESS_APP_GROUP_XMLID = 'custom_rights.group_access_app'


class ResUsersAccessApp(models.Model):
    _inherit = 'res.users'

    access_app = fields.Boolean(
        string='Access App',
        compute='_compute_access_app',
        inverse='_inverse_access_app',
        search='_search_access_app',
        help='If enabled, this user is allowed to view and open the Apps menu.',
    )

    def _compute_access_app(self):
        apps_group = self.env.ref(ACCESS_APP_GROUP_XMLID, raise_if_not_found=False)
        for user in self:
            if not apps_group:
                user.access_app = False
            else:
                user.access_app = apps_group in user.group_ids

    def _inverse_access_app(self):
        apps_group = self.env.ref(ACCESS_APP_GROUP_XMLID, raise_if_not_found=False)
        if not apps_group:
            return
        for user in self:
            if user.access_app:
                if apps_group not in user.group_ids:
                    user.sudo().write({'group_ids': [(4, apps_group.id)]})
            else:
                if apps_group in user.group_ids:
                    user.sudo().write({'group_ids': [(3, apps_group.id)]})
        self.env.registry.clear_cache()

    def _search_access_app(self, operator, value):
        apps_group = self.env.ref(ACCESS_APP_GROUP_XMLID, raise_if_not_found=False)
        if not apps_group:
            return []
        positive = (operator == '=' and bool(value)) or (operator == '!=' and not bool(value))
        return [('id', 'in' if positive else 'not in', apps_group.user_ids.ids)]

    def action_toggle_access_app(self):
        """Toggle the Access App right on the selected user(s)."""
        for user in self:
            user.access_app = not user.access_app

        enabled = all(self.mapped('access_app'))
        state_label = _('enabled') if enabled else _('disabled')
        next_action = (
            {'type': 'ir.actions.client', 'tag': 'reload_context'}
            if self.env.user in self
            else {'type': 'ir.actions.client', 'tag': 'soft_reload'}
        )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Access App Updated'),
                'message': _('Access App has been %s for %s.') % (state_label, ', '.join(self.mapped('name'))),
                'type': 'success',
                'sticky': False,
                'next': next_action,
            },
        }
