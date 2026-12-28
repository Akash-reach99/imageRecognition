-- Keep private delivery references separate from browser-visible prediction data.
create table image_suite.history_media (
    folder text not null check (folder in ('processed', 'uploads')),
    filename text not null,
    image_id bigint not null references image_suite.upload_history(id) on delete cascade,
    url text not null,
    primary key (folder, filename)
);
create index history_media_parent on image_suite.history_media(image_id);
alter table image_suite.history_media enable row level security;
revoke all on image_suite.history_media from public, anon, authenticated, service_role;
grant select, insert, delete on image_suite.history_media to image_suite_app;
create policy flask_server on image_suite.history_media for all to image_suite_app
    using (current_user = 'image_suite_app') with check (current_user = 'image_suite_app');

-- Server-rendered edits have their own owner without a history parent.
alter table image_suite.standalone_media add column cloud_url text;
