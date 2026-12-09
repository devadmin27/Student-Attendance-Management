# Generated manually for Advisor Management Phase 1
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("advisor_management", "0001_initial"),
    ]

    operations = [
        # Partial unique: one active (not ended) advisor link per (group, instructor)
        migrations.RunSQL(
            sql=(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_advisor_group_advisor_active "
                "ON advisor_group_advisors (advisor_group_id, instructor_id) "
                "WHERE ended_at IS NULL;"
            ),
            reverse_sql="DROP INDEX IF EXISTS uq_advisor_group_advisor_active;",
        ),
        # Partial unique: a student can appear once as an active membership row in the same group
        migrations.RunSQL(
            sql=(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_advisor_group_membership_active_student "
                "ON advisor_group_memberships (advisor_group_id, student_id) "
                "WHERE ended_at IS NULL;"
            ),
            reverse_sql="DROP INDEX IF EXISTS uq_advisor_group_membership_active_student;",
        ),
        # D2 (partial): at most one active primary membership per student across groups.
        # "active group" is enforced in service layer (group.status must be active when setting primary).
        migrations.RunSQL(
            sql=(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_advisor_membership_one_primary_per_student "
                "ON advisor_group_memberships (student_id) "
                "WHERE is_primary = TRUE AND ended_at IS NULL;"
            ),
            reverse_sql="DROP INDEX IF EXISTS uq_advisor_membership_one_primary_per_student;",
        ),
    ]
