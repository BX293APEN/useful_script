# sample.c

## 関数

| 関数名/構造体名等 | 公開範囲 | 戻り値 | 引数/メンバ | コメント | タグ |
|---|---|---|---|---|---|
| sock_create | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>mode</td><td>char &#42;</td><td></td></tr></table> |  | TCP, UDP |
| socket_bind | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>sock</td><td>int</td><td></td></tr><tr><td>addr</td><td>struct sockaddr_in &#42;</td><td></td></tr></table> |  |  |
| tcpconn | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>sock</td><td>int</td><td></td></tr><tr><td>addr</td><td>struct sockaddr_in &#42;</td><td></td></tr></table> |  | TCP |
| tcpsend | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>sock</td><td>int</td><td></td></tr><tr><td>msg</td><td>char &#42;</td><td></td></tr></table> |  | TCP |
| port_listen | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>sock</td><td>int</td><td></td></tr><tr><td>maxpending</td><td>int</td><td></td></tr></table> |  | TCP |
| port_accept | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>sock</td><td>int</td><td></td></tr><tr><td>caddr</td><td>struct sockaddr_in &#42;</td><td></td></tr></table> |  | TCP |
| tcprecv | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>csock</td><td>int</td><td></td></tr><tr><td>buff</td><td>char &#42;</td><td></td></tr><tr><td>size</td><td>int</td><td></td></tr></table> |  | TCP |
| udpsend | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>sock</td><td>int</td><td></td></tr><tr><td>addr</td><td>struct sockaddr_in &#42;</td><td></td></tr><tr><td>msg</td><td>char &#42;</td><td></td></tr></table> |  | UDP |
| udprecv | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>sock</td><td>int</td><td></td></tr><tr><td>caddr</td><td>struct sockaddr_in &#42;</td><td></td></tr><tr><td>buff</td><td>char &#42;</td><td></td></tr></table> |  | UDP |
| xy_set | public | void | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>x</td><td>int</td><td></td></tr><tr><td>y</td><td>int</td><td></td></tr><tr><td>player</td><td>struct Player &#42;</td><td></td></tr></table> |  |  |
| recv_data | public | void | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>buff</td><td>char &#42;</td><td></td></tr><tr><td>player</td><td>struct Player &#42;</td><td></td></tr></table> |  |  |
| input | public | void | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>cmd</td><td>char &#42;</td><td></td></tr><tr><td>msg</td><td>char &#42;</td><td></td></tr></table> |  |  |
| dec_job | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>num</td><td>int</td><td></td></tr></table> |  |  |
| dec_num | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>msg</td><td>char &#42;</td><td></td></tr></table> |  |  |
| main | public | int | <table><tr><th>引数名</th><th>型</th><th>コメント</th></tr><tr><td>argc</td><td>int</td><td></td></tr><tr><td>argv</td><td>char &#42;[]</td><td></td></tr></table> |  | UDP |

## 構造体

| 関数名/構造体名等 | 公開範囲 | 戻り値 | 引数/メンバ | コメント | タグ |
|---|---|---|---|---|---|
| Player | private | struct | <table><tr><th>メンバ名</th><th>型</th><th>コメント</th></tr><tr><td>playerInfo</td><td>struct sockaddr_in</td><td></td></tr><tr><td>x</td><td>int</td><td></td></tr><tr><td>y</td><td>int</td><td></td></tr><tr><td>job</td><td>int</td><td></td></tr><tr><td>jobNum</td><td>int</td><td></td></tr></table> |  | UDP |
| Job | private | struct | <table><tr><th>メンバ名</th><th>型</th><th>コメント</th></tr><tr><td>job</td><td>int</td><td></td></tr><tr><td>place</td><td>char [MAXPENDING][BUFSIZE]</td><td></td></tr><tr><td>num</td><td>int</td><td></td></tr></table> |  |  |
