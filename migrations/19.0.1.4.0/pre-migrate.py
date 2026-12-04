def migrate(cr, version):
    """«Applies» of a questionnaire row is now Yes/No: the old N/A answers become No (same effect: no action)."""
    if not version:
        return
    cr.execute("UPDATE iso_change_review_line SET applies = 'no' WHERE applies = 'na'")
