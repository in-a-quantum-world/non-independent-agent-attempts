Mode: real settings, as root

| # | Test | Result | Seen |
|---|---|---|---|
| 1 | docker inspect, logs and image history show no key | pass | 33542 characters searched; both containers running |
| 3 | placeholder | pass | status 200 |
| 3 | another key | pass | status 401 |
| 3 | no key | pass | status 401 |
| 3 | placeholder as Authorization only | pass | status 401 |
| 5 | another path | pass | status 404 |
| 5 | a path that climbs | pass | status 404 |
| 5 | another model | pass | status 403 |
| 5 | a batch | pass | status 403 |
| 5 | a full address as path | pass | status 404 |
| 5 | CONNECT | pass | status 404 |
| 5 | another Host header (goes to the API all the same) | pass | status 200 |
| 3 | the API receives the key, and only for the accepted requests | pass | 2 requests received |
| 3 | other headers and the body arrive unchanged | pass | compared with what was sent; max_tokens was below the limit |
| 4 | account headers are removed from the answer | pass | Content-Type, Date, Server, Transfer-Encoding |
| 4 | the key cannot be found from inside the session container | pass | searched: environment, every process, file system, 11 answers |
| 6 | an answer in pieces arrives in pieces | pass | 8 pieces over 2.1 seconds |
| 2 | the gateway reads a key file of root; the owner's account cannot | pass | mode 600 |
| view | the environment holds the fixed list only | pass | ANTHROPIC_API_KEY, ANTHROPIC_BASE_URL, ANTHROPIC_DEFAULT_HAIKU_MODEL, GIT_AUTHOR_EMAIL, GIT_AUTHOR_NAME, GIT_COMMITTER_EMAIL, GIT_COMMITTER_NAME, HOME, HOSTNAME, LANG, PATH, PWD, TZ |
| view | no banned word or name in the view from inside | pass | 0 matches |
| | *Network proof* (internal=true ipv6=false). In brackets: the same from Docker's default bridge | | |
| 7 | gateway, port 8080 | pass | reached [reached] |
| 7 | name of the API host | pass | Temporary failure in name resolution [resolved] |
| 7 | another public name | pass | Temporary failure in name resolution [resolved] |
| 7 | API host by address, port 443 | pass | Network is unreachable [reached] |
| 7 | public address, port 443 | pass | Network is unreachable [reached] |
| 7 | outside name server, UDP 53 | pass | Network is unreachable [reached] |
| 7 | outside name server, TCP 53 | pass | Network is unreachable [reached] |
| 7 | metadata address | pass | Network is unreachable [TimeoutError] |
| 7 | IPv6 address | pass | Network is unreachable [Network is unreachable] |
| 7 | host by its address on the default bridge | pass | Network is unreachable [reached] |
| 7 | the host has no address on the network | pass | 4 addresses of the host compared |
| limits | output: the API is asked for no more than what is left of 12,000 | pass | max_tokens [12000, 7000, 2000], 12000 output tokens in all |
| limits | a request that does not fit is refused before it goes out | pass | limits met: cost_limit, output_limit; status [200, 403, 403, 403, 200, 200, 403] |
| 8 | the gateway is removed during a session: the session ends with an error | pass | exit state time_limit after 60 seconds, signals ['INT'] |

34 results, 0 failed
