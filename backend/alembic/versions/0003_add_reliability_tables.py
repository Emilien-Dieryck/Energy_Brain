"""Add PHASE 4 reliability tables

Revision ID: 0003
Revises: 0002
Create Date: 2026-04-09 15:45:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = '0003'
down_revision = '0002_add_agents_table'
branch_labels = None
depends_on = None


def upgrade():
    """Create PHASE 4 reliability tables"""
    
    # Create message_status enum
    message_status_enum = postgresql.ENUM(
        'pending', 'sent', 'acked', 'delivered', 'failed', 'cancelled',
        name='messagestatus',
        create_type=False,
    )
    message_status_enum.create(op.get_bind(), checkfirst=True)
    
    # Create agent_status enum
    agent_status_enum = postgresql.ENUM(
        'unknown', 'online', 'online_degraded', 'offline', 'disconnected',
        name='agentstatus',
        create_type=False,
    )
    agent_status_enum.create(op.get_bind(), checkfirst=True)
    
    # Create queue_status enum
    queue_status_enum = postgresql.ENUM(
        'queued', 'sent', 'executed', 'failed', 'cancelled',
        name='queuestatus',
        create_type=False,
    )
    queue_status_enum.create(op.get_bind(), checkfirst=True)
    
    # 1. Create reliable_messages table
    op.create_table(
        'reliable_messages',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('message_id', sa.String(255), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('agent_id', sa.Integer(), nullable=True),
        sa.Column('device_id', sa.Integer(), nullable=True),
        sa.Column('type', sa.String(50), nullable=False),
        sa.Column('payload', postgresql.JSON(astext_type=sa.Text()), nullable=False),
        sa.Column('metadata', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('status', message_status_enum, nullable=False, server_default='pending'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_sent_at', sa.DateTime(), nullable=True),
        sa.Column('acked_at', sa.DateTime(), nullable=True),
        sa.Column('delivered_at', sa.DateTime(), nullable=True),
        sa.Column('failed_at', sa.DateTime(), nullable=True),
        sa.Column('retry_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('max_retries', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('next_retry_at', sa.DateTime(), nullable=True),
        sa.Column('timeout_ms', sa.Integer(), nullable=False, server_default='30000'),
        sa.Column('request_id', sa.UUID(), nullable=True),
        sa.Column('correlation_id', sa.UUID(), nullable=True),
        sa.Column('requires_ack', sa.Boolean(), nullable=False, server_default='true'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.ForeignKeyConstraint(['device_id'], ['devices.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('message_id', name='unique_message_id'),
    )
    op.create_index('idx_pending_retry', 'reliable_messages', ['status', 'next_retry_at'])
    op.create_index('idx_user_agent_pending', 'reliable_messages', ['user_id', 'agent_id', 'status'])
    op.create_index('idx_correlation_trace', 'reliable_messages', ['correlation_id'])
    op.create_index('idx_status_created', 'reliable_messages', ['status', 'created_at'])
    op.create_index(op.f('ix_reliable_messages_agent_id'), 'reliable_messages', ['agent_id'])
    op.create_index(op.f('ix_reliable_messages_message_id'), 'reliable_messages', ['message_id'])
    op.create_index(op.f('ix_reliable_messages_request_id'), 'reliable_messages', ['request_id'])
    op.create_index(op.f('ix_reliable_messages_user_id'), 'reliable_messages', ['user_id'])
    
    # 2. Create agent_states table
    op.create_table(
        'agent_states',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('agent_id', sa.Integer(), nullable=False),
        sa.Column('status', agent_status_enum, nullable=False, server_default='unknown'),
        sa.Column('is_connected', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('connection_quality', sa.Float(), nullable=False, server_default='0'),
        sa.Column('last_heartbeat_at', sa.DateTime(), nullable=True),
        sa.Column('heartbeat_interval_s', sa.Integer(), nullable=False, server_default='60'),
        sa.Column('missed_heartbeats', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('message_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('ack_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('error_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('last_error', sa.String(500), nullable=True),
        sa.Column('last_error_at', sa.DateTime(), nullable=True),
        sa.Column('device_count', sa.Integer(), nullable=True),
        sa.Column('last_device_sync_at', sa.DateTime(), nullable=True),
        sa.Column('connected_at', sa.DateTime(), nullable=True),
        sa.Column('disconnected_at', sa.DateTime(), nullable=True),
        sa.Column('reconnect_attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('ping_ms', sa.Integer(), nullable=True),
        sa.Column('latency_p50', sa.Integer(), nullable=True),
        sa.Column('latency_p95', sa.Integer(), nullable=True),
        sa.Column('latency_p99', sa.Integer(), nullable=True),
        sa.Column('uptime_seconds', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('downtime_seconds', sa.Integer(), nullable=False, server_default='0'),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('agent_id', name='unique_agent_state'),
    )
    op.create_index('idx_agent_status', 'agent_states', ['agent_id', 'status'])
    op.create_index('idx_last_heartbeat', 'agent_states', ['last_heartbeat_at'])
    op.create_index('idx_connection_quality', 'agent_states', ['connection_quality'])
    op.create_index(op.f('ix_agent_states_status'), 'agent_states', ['status'])
    
    # 3. Create command_queues table
    op.create_table(
        'command_queues',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('agent_id', sa.Integer(), nullable=False),
        sa.Column('device_id', sa.Integer(), nullable=False),
        sa.Column('action', sa.String(50), nullable=False),
        sa.Column('payload', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('status', queue_status_enum, nullable=False, server_default='queued'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('dequeued_at', sa.DateTime(), nullable=True),
        sa.Column('executed_at', sa.DateTime(), nullable=True),
        sa.Column('failed_at', sa.DateTime(), nullable=True),
        sa.Column('retry_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('max_retries', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('correlation_id', sa.UUID(), nullable=True),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.ForeignKeyConstraint(['device_id'], ['devices.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('idx_queue_agent_status', 'command_queues', ['agent_id', 'status'])
    op.create_index('idx_queue_age', 'command_queues', ['created_at'])
    op.create_index('idx_queue_user_agent', 'command_queues', ['user_id', 'agent_id', 'status'])
    op.create_index(op.f('ix_command_queues_agent_id'), 'command_queues', ['agent_id'])
    op.create_index(op.f('ix_command_queues_correlation_id'), 'command_queues', ['correlation_id'])
    op.create_index(op.f('ix_command_queues_user_id'), 'command_queues', ['user_id'])
    op.create_index(op.f('ix_command_queues_status'), 'command_queues', ['status'])
    
    # 4. Create device_agents table
    op.create_table(
        'device_agents',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('device_id', sa.Integer(), nullable=False),
        sa.Column('agent_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('priority', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('last_command_at', sa.DateTime(), nullable=True),
        sa.Column('success_rate', sa.Float(), nullable=False, server_default='0'),
        sa.Column('latency_ms', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['agent_id'], ['agents.id']),
        sa.ForeignKeyConstraint(['device_id'], ['devices.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('device_id', 'agent_id', name='unique_device_agent'),
    )
    op.create_index('idx_user_device', 'device_agents', ['user_id', 'device_id'])
    op.create_index('idx_device_agents', 'device_agents', ['device_id', 'is_primary'])
    op.create_index('idx_agent_devices', 'device_agents', ['agent_id', 'device_id'])
    op.create_index(op.f('ix_device_agents_agent_id'), 'device_agents', ['agent_id'])
    op.create_index(op.f('ix_device_agents_device_id'), 'device_agents', ['device_id'])
    op.create_index(op.f('ix_device_agents_user_id'), 'device_agents', ['user_id'])


def downgrade():
    """Rollback PHASE 4 tables"""
    
    # Drop device_agents
    op.drop_index('idx_agent_devices', table_name='device_agents')
    op.drop_index('idx_device_agents', table_name='device_agents')
    op.drop_index('idx_user_device', table_name='device_agents')
    op.drop_index(op.f('ix_device_agents_user_id'), table_name='device_agents')
    op.drop_index(op.f('ix_device_agents_device_id'), table_name='device_agents')
    op.drop_index(op.f('ix_device_agents_agent_id'), table_name='device_agents')
    op.drop_table('device_agents')
    
    # Drop command_queues
    op.drop_index(op.f('ix_command_queues_status'), table_name='command_queues')
    op.drop_index(op.f('ix_command_queues_user_id'), table_name='command_queues')
    op.drop_index(op.f('ix_command_queues_correlation_id'), table_name='command_queues')
    op.drop_index(op.f('ix_command_queues_agent_id'), table_name='command_queues')
    op.drop_index('idx_queue_user_agent', table_name='command_queues')
    op.drop_index('idx_queue_age', table_name='command_queues')
    op.drop_index('idx_queue_agent_status', table_name='command_queues')
    op.drop_table('command_queues')
    
    # Drop agent_states
    op.drop_index(op.f('ix_agent_states_status'), table_name='agent_states')
    op.drop_index('idx_connection_quality', table_name='agent_states')
    op.drop_index('idx_last_heartbeat', table_name='agent_states')
    op.drop_index('idx_agent_status', table_name='agent_states')
    op.drop_table('agent_states')
    
    # Drop reliable_messages
    op.drop_index(op.f('ix_reliable_messages_user_id'), table_name='reliable_messages')
    op.drop_index(op.f('ix_reliable_messages_request_id'), table_name='reliable_messages')
    op.drop_index(op.f('ix_reliable_messages_message_id'), table_name='reliable_messages')
    op.drop_index(op.f('ix_reliable_messages_agent_id'), table_name='reliable_messages')
    op.drop_index('idx_status_created', table_name='reliable_messages')
    op.drop_index('idx_correlation_trace', table_name='reliable_messages')
    op.drop_index('idx_user_agent_pending', table_name='reliable_messages')
    op.drop_index('idx_pending_retry', table_name='reliable_messages')
    op.drop_table('reliable_messages')
    
    # Drop enums
    op.execute('DROP TYPE IF EXISTS queuestatus')
    op.execute('DROP TYPE IF EXISTS agentstatus')
    op.execute('DROP TYPE IF EXISTS messagestatus')
