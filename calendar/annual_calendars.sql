CREATE TABLE IF NOT EXISTS public.annual_calendars (
  year integer PRIMARY KEY CHECK (year BETWEEN 1900 AND 2200),
  document jsonb NOT NULL CHECK (jsonb_typeof(document) = 'object' AND document->>'year' = year::text),
  updated_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE public.annual_calendars ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.annual_calendars FROM anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.annual_calendars TO service_role;
