# ADR 0006: The security headers come from a Tomcat valve

Date: 2026-12-26
Status: accepted

## Context

ADR 0005, part 5, says that one filter does the Host, Origin, fetch-site and header checks and sets the CSP for every answer, error pages included. A filter is too late for that last part. Tomcat refuses a malformed request before any filter runs, and in a trial those answers had none of our headers.

## Decision

The headers are set before the checks, by a valve on Tomcat's engine. The filter still does the checks. Nothing else in ADR 0005 changes. The owner agreed to this, and approving spec 024 accepts it.

## Consequences

Tomcat's own refusals carry the headers too. The app now depends on Tomcat in one more place, so another web server would need its own way to do this. `OPTIONS *` never reaches the valve's normal path: Tomcat only writes it to the access log, so the valve is also an access log and answers it there.
