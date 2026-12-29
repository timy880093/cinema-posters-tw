-- 網友回報，只有接收程式能讀寫
create table public.reports (
  id bigint generated always as identity primary key,
  event_id text not null check (event_id ~ '^[a-z0-9-]{1,160}$'),
  venue text not null check (char_length(venue) between 1 and 120),
  -- 同一公告有多款海報時的順序，單款為 0
  poster smallint not null check (poster between 0 and 15),
  sold_out boolean not null,
  -- 每天更換的訪客代碼，僅用來避免重複，滿一天後清除
  visitor text check (visitor ~ '^[0-9a-f]{64}$'),
  created_at timestamptz not null default now(),
  unique (visitor, event_id, venue, poster)
);
create index reports_event on public.reports (event_id, created_at);

alter table public.reports enable row level security;
revoke all on public.reports from public, anon, authenticated;
grant select, insert, update, delete on public.reports to service_role;

create function public.submit_report(
  p_event text, p_venue text, p_poster smallint, p_sold_out boolean, p_visitor text
) returns boolean
language plpgsql
set search_path = ''
as $$
begin
  if p_visitor is null then return false; end if;
  -- 同一訪客的請求依序處理，避免同時送出而超過上限
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_visitor, 0));
  update public.reports set visitor = null
    where visitor is not null and created_at < now() - interval '1 day';
  delete from public.reports where created_at < now() - interval '60 days';
  if (select count(*) from public.reports
      where visitor = p_visitor
        and (event_id, venue, poster) is distinct from (p_event, p_venue, p_poster)) >= 20 then
    return false;
  end if;
  insert into public.reports (event_id, venue, poster, sold_out, visitor)
    values (p_event, p_venue, p_poster, p_sold_out, p_visitor)
    on conflict (visitor, event_id, venue, poster)
    do update set sold_out = excluded.sold_out, created_at = now();
  return true;
end;
$$;

create function public.report_summary(p_event text)
returns table (venue text, poster smallint, sold_out boolean, reports bigint, latest timestamptz)
language sql
stable
set search_path = ''
as $$
  select r.venue, r.poster, r.sold_out, count(*), max(r.created_at)
  from public.reports r
  where r.event_id = p_event and r.created_at > now() - interval '7 days'
  group by r.venue, r.poster, r.sold_out;
$$;

revoke execute on function public.submit_report(text, text, smallint, boolean, text) from public, anon, authenticated;
revoke execute on function public.report_summary(text) from public, anon, authenticated;
grant execute on function public.submit_report(text, text, smallint, boolean, text) to service_role;
grant execute on function public.report_summary(text) to service_role;
