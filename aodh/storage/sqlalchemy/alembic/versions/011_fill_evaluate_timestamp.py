# Copyright 2026 OpenStack Foundation
#
#    Licensed under the Apache License, Version 2.0 (the "License"); you may
#    not use this file except in compliance with the License. You may obtain
#    a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
#    WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
#    License for the specific language governing permissions and limitations
#    under the License.
#

"""Fill missing or future evaluate_timestamp of alarms

Revision ID: 011
Revises: 010
Create Date: 2026-11-08 12:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = '011'
down_revision = '010'
branch_labels = None
depends_on = None

from alembic import op
from oslo_utils import timeutils
import sqlalchemy as sa


def upgrade():
    # The alarms with a NULL or a future evaluate_timestamp are not
    # selected by the evaluator.
    alarm = sa.sql.table(
        'alarm', sa.sql.column('evaluate_timestamp', sa.DateTime()))
    now = timeutils.utcnow()
    op.execute(
        alarm.update().where(
            sa.or_(alarm.c.evaluate_timestamp.is_(None),
                   alarm.c.evaluate_timestamp > now)
        ).values(evaluate_timestamp=now))
