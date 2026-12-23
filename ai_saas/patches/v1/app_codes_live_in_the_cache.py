"""
The Patrão one-time codes moved to the cache (mz_connect.codes). Remove the doctype that kept them and
its table, which holds only spent codes (hashes) and the numbers and emails they went to.
"""

import frappe

DOCTYPE = "MZ App Code"


def execute():
	frappe.delete_doc("DocType", DOCTYPE, ignore_missing=True, force=True)
	frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{DOCTYPE}`")
