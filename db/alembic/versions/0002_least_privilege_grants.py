"""Apply least-privilege table and view grants for lalafo_app and lalafo_ml_reader.

Revision ID: 0002_least_privilege_grants
Revises: 0001_initial_schema
Create Date: 2026-12-16
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0002_least_privilege_grants"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
            REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;

            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lalafo_app') THEN
                GRANT SELECT, INSERT, UPDATE ON
                    sources,
                    categories,
                    locations,
                    listings,
                    scrape_runs,
                    ml_models
                TO lalafo_app;

                -- Append-only audit tables: disallow UPDATE/DELETE/TRUNCATE
                GRANT SELECT, INSERT ON
                    listing_price_history,
                    price_predictions
                TO lalafo_app;

                GRANT SELECT ON v_ml_training_dataset TO lalafo_app;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO lalafo_app;
            END IF;

            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lalafo_ml_reader') THEN
                GRANT SELECT ON
                    v_ml_training_dataset,
                    sources,
                    categories,
                    locations,
                    listings,
                    listing_price_history,
                    ml_models
                TO lalafo_ml_reader;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lalafo_app') THEN
                REVOKE ALL ON ALL TABLES IN SCHEMA public FROM lalafo_app;
                REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM lalafo_app;
            END IF;

            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lalafo_ml_reader') THEN
                REVOKE ALL ON ALL TABLES IN SCHEMA public FROM lalafo_ml_reader;
            END IF;
        END $$;
        """
    )
