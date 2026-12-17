# Copyright 2015 Huawei Technologies Co., Ltd.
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

import abc
import datetime
from unittest import mock

from alembic import command
from oslo_db.sqlalchemy import enginefacade
from oslo_db.sqlalchemy import test_migrations
from oslo_utils import timeutils

from aodh.storage import models as alarm_models
from aodh.storage.sqlalchemy import models
from aodh.tests import base
from aodh.tests import constants
from aodh.tests.functional import db as tests_db


class ABCSkip(base.SkipNotImplementedMeta, abc.ABCMeta):
    pass


class ModelsMigrationsSync(tests_db.TestBase,
                           test_migrations.ModelsMigrationsSync,
                           metaclass=ABCSkip):

    def setUp(self):
        super().setUp()
        self.db = mock.Mock()

    @staticmethod
    def get_metadata():
        return models.Base.metadata

    def get_engine(self):
        return enginefacade.writer.get_engine()

    def db_sync(self, engine):
        pass


class TestMigration011(tests_db.TestBase):
    """Fill the missing or future evaluate_timestamp of the alarms."""

    def _alembic(self, func, revision):
        cfg = self.alarm_conn._get_alembic_config()
        engine = enginefacade.writer.get_engine()
        with engine.connect() as conn, conn.begin():
            cfg.attributes['connection'] = conn
            func(cfg, revision)

    def _create_alarm(self, alarm_id, evaluate_timestamp):
        alarm = alarm_models.Alarm(
            alarm_id=alarm_id, enabled=True,
            type='gnocchi_aggregation_by_metrics_threshold',
            name=alarm_id, description=alarm_id,
            timestamp=constants.MIN_DATETIME, user_id='user',
            project_id='project', state='insufficient data',
            state_reason='insufficient data',
            state_timestamp=constants.MIN_DATETIME, ok_actions=[],
            alarm_actions=[], insufficient_data_actions=[],
            repeat_actions=False, time_constraints=[],
            rule=dict(comparison_operator='gt', threshold=1,
                      aggregation_method='mean', evaluation_periods=1,
                      granularity=60,
                      metrics=['41869681-5776-46d6-91ed-cccc43b6e4e3']))
        alarm = self.alarm_conn.create_alarm(alarm)
        alarm.evaluate_timestamp = evaluate_timestamp
        self.alarm_conn.update_alarm(alarm)

    def _evaluate_timestamps(self):
        return {a.alarm_id: a.evaluate_timestamp
                for a in self.alarm_conn.get_alarms()}

    def test_upgrade(self):
        past = datetime.datetime(2000, 1, 1)
        self._alembic(command.stamp, '010')
        self._create_alarm('past', past)
        self._create_alarm('null', None)
        self._create_alarm('future', datetime.datetime(2999, 1, 1))
        self.assertIsNone(self._evaluate_timestamps()['null'])

        before = timeutils.utcnow()
        self._alembic(command.upgrade, 'head')
        after = timeutils.utcnow()

        evaluate_timestamps = self._evaluate_timestamps()
        self.assertEqual(past, evaluate_timestamps['past'])
        # MySQL stores the value without the fractional seconds
        for alarm_id in ('null', 'future'):
            self.assertLessEqual(before.replace(microsecond=0),
                                 evaluate_timestamps[alarm_id])
            self.assertLessEqual(evaluate_timestamps[alarm_id],
                                 after + datetime.timedelta(seconds=1))
        # all the alarms are selected again by the query of the evaluator
        alarms = self.alarm_conn.get_alarms(
            enabled=True, type={'ne': 'event'},
            evaluate_timestamp={'lt': after + datetime.timedelta(seconds=1)})
        self.assertEqual(['future', 'null', 'past'],
                         sorted(a.alarm_id for a in alarms))
