-- 在 SQL Editor 執行，任一項不符即報錯，結束時全部還原
begin;
do $$
declare
  me text := repeat('a', 64);
  n bigint;
begin
  assert public.submit_report('test-a', '甲館', 0::smallint, true, me);
  assert public.submit_report('test-a', '甲館', 0::smallint, false, me);
  select count(*) into n from public.reports where event_id = 'test-a';
  assert n = 1, '同一人改選應更新原回報';
  assert not (select sold_out from public.reports where event_id = 'test-a'), '應採最後一次選擇';

  for i in 1..19 loop
    assert public.submit_report('test-' || i, '甲館', 0::smallint, true, me);
  end loop;
  assert not public.submit_report('test-over', '甲館', 0::smallint, true, me), '每人每天上限 20 筆';
  assert public.submit_report('test-a', '甲館', 0::smallint, true, me), '達上限仍可更正原回報';
  assert public.submit_report('test-a', '甲館', 0::smallint, true, repeat('b', 64));
  assert (select reports from public.report_summary('test-a')) = 2, '統計應為兩筆';

  update public.reports set created_at = now() - interval '8 days' where visitor = me;
  assert (select reports from public.report_summary('test-a')) = 1, '超過 7 天不列入統計';
  update public.reports set created_at = now() - interval '61 days' where event_id = 'test-1';
  assert public.submit_report('test-b', '甲館', 0::smallint, true, repeat('c', 64));
  assert not exists (select from public.reports where event_id = 'test-1'), '超過 60 天應刪除';
  assert not exists (select from public.reports where visitor = me), '滿一天應清除訪客代碼';

  begin
    perform public.submit_report('Bad ID', '甲館', 0::smallint, true, me);
    assert false, '應拒絕不合格的活動編號';
  exception when check_violation then null;
  end;
  begin
    perform public.submit_report('test-a', '', 16::smallint, true, me);
    assert false, '應拒絕空白分店與過大的款式';
  exception when check_violation then null;
  end;

  assert not public.submit_report('test-a', '甲館', 0::smallint, true, null), '沒有訪客代碼不得寫入';

  assert (select relrowsecurity from pg_class where oid = 'public.reports'::regclass);
  for r in 1..2 loop
    assert not has_table_privilege((array['anon', 'authenticated'])[r], 'public.reports', 'select, insert, update, delete, truncate');
    assert not has_function_privilege((array['anon', 'authenticated'])[r], 'public.submit_report(text,text,smallint,boolean,text)', 'execute');
    assert not has_function_privilege((array['anon', 'authenticated'])[r], 'public.report_summary(text)', 'execute');
  end loop;
  assert has_function_privilege('service_role', 'public.submit_report(text,text,smallint,boolean,text)', 'execute');
end;
$$;
rollback;
select 'PASS ' || count(*) as result from public.reports;
