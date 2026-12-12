---
displayName: Linked PR closeout
enabled: true
stage: intake
triggers:
  - provider: github
    event: pull_request_merged
    filter:
      repos:
        - ngoluuduythai/Warp-Factories
      labels:
        - factory:thai-software
      skip_bots: all
  - provider: github
    event: pull_request_closed
    filter:
      repos:
        - ngoluuduythai/Warp-Factories
      labels:
        - factory:thai-software
      skip_bots: all
---

Inspect the actual merge or closure state of the factory-labeled PR and update
the associated work item once. Deduplicate deliveries; a merge can also produce
a closed event. This event is lifecycle evidence, not permission to start a new
implementation, reopen the PR, merge anything, or deploy.
