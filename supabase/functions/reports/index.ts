import {createHandler} from './handler.mjs';

Deno.serve(createHandler({
  url: Deno.env.get('SUPABASE_URL'),
  key: JSON.parse(Deno.env.get('SUPABASE_SECRET_KEYS')!).default,
  turnstile: Deno.env.get('TURNSTILE_SECRET_KEY'),
}));
