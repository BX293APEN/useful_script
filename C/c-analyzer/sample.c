/*
* onis2UDP.c (サーバ)
*
*/
#include <arpa/inet.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#include <time.h>
#define BUFSIZE 1024
#define MAXPENDING 256 // 最大接続台数
#define FIELD_BLOCK 20

int sock_create(char *mode){
    int sock;
    if (strcmp(mode, "tcp") == 0){
        sock = socket (PF_INET, SOCK_STREAM, IPPROTO_TCP); /* ソケットを作成 (TCP) */
        if (sock < 0) { 
            perror("socket() failed");
            return -1;
        }
    }
    else if (strcmp(mode, "udp") == 0){
        sock = socket (PF_INET, SOCK_DGRAM, IPPROTO_UDP); /* ソケットを作成する (UDP)*/
        if (sock < 0) { 
            perror("socket() failed");
            return -1;
        }
    }
    else{
        perror("socket() failed");
        return -1;
    }
    return sock;
}

int socket_bind(int sock, struct sockaddr_in *addr){ /* ポートに結びつける */
    int addrSize = sizeof(*addr);
    if (bind(sock, (struct sockaddr *)addr, addrSize) < 0) { 
        perror("bind() failed");
        return 1;
    }
    return 0;
}

int tcpconn(int sock, struct sockaddr_in *addr){ /* 接続する */
    if (connect(sock, (struct sockaddr *)addr, sizeof(*addr)) < 0) { 
        perror("connect() failed");
        return 1;
    }
    return 0;
}

int tcpsend(int sock, char *msg){ /* 送信する */
    int len = strlen(msg);
    if (send(sock, msg, len, 0) != len) {
        perror("send() failed");
        return 1;
    }
    return 0;
}

int port_listen(int sock, int maxpending){
    if (listen(sock, maxpending) < 0) {
        perror("listen() failed");
        return 1;
    }
    return 0;
}

int port_accept(int sock, struct sockaddr_in *caddr){
    int csock;
    unsigned int csize = sizeof(*caddr);
    csock = accept(sock, (struct sockaddr *)caddr, &csize);
    if (csock< 0) {
        perror ("accept() failed");
        return -1;
    }
    return csock;
}

int tcprecv(int csock, char* buff, int size){ /* 受信する */
    int bytes;
    bytes = recv(csock, buff, size, 0);
    if (bytes < 0) { // 空文字をエラーにしない
        perror("recv() failed");
        return 1;
    }
    buff[bytes] = '\0'; /* 文字列として扱うため最後を \0 で終端して表示する */ 
    return 0;
}

int udpsend(int sock, struct sockaddr_in *addr, char *msg){ /* 送信 */
    int len = strlen(msg);
    int addrSize = sizeof(*addr);
    if (sendto(sock, msg, len, 0, (struct sockaddr *)addr, addrSize) != len){
        perror("sendto() failed");
        return 1;
    }
    return 0;
}


int udprecv(int sock, struct sockaddr_in *caddr, char* buff){ /* 受信する */
    int bytes;
    unsigned int csize = sizeof(*caddr);

    bytes = recvfrom (sock, buff, BUFSIZE - 1, 0, (struct sockaddr *)caddr, &csize);
    if ((bytes) < 0) { // 空文字をエラーにしない
        perror("recvfrom() failed");
        return 1;
    }
    buff[bytes] = '\0'; /* 文字列として扱うため最後を \0 で終端して表示する */ 
    return 0;
}


struct Player{
    struct sockaddr_in playerInfo;
    int x;
    int y;
    int job;
    int jobNum;
};

struct Job{
    int job;
    char place[MAXPENDING][BUFSIZE];
    int num;
};

void xy_set(int x, int y, struct Player *player){
    player -> x = (player -> x + x + FIELD_BLOCK) % FIELD_BLOCK;
    player -> y = (player -> y + y + FIELD_BLOCK) % FIELD_BLOCK;
}

void recv_data(char* buff, struct Player *player){
    if      (buff[0] =='w') xy_set(0, -1, player);
    else if (buff[0] =='a') xy_set(-1, 0, player);
    else if (buff[0] =='s') xy_set(0, 1, player);
    else if (buff[0] =='d') xy_set(1, 0, player);
    else if (buff[0] =='e') xy_set(0, 0, player);
}

void input(char *cmd, char *msg){
    printf("%s\n", msg);
    cmd[0] = '\0';
    while (cmd[0] == '\n' || cmd[0] == '\0') {
        fgets(cmd, BUFSIZE, stdin);
    }
}

int dec_job(int num){
    int job;
    job = num % 2;
    return job;
}

int dec_num(char *msg){
    char cmd[BUFSIZE];
    int num;
    input(cmd, msg);
    num = atoi(cmd);
    while (num < 2){
        printf("%d < 2\n対戦出来ません\n", num);
        input(cmd, msg);
        num = atoi(cmd);
    }
    return num;
}

int main(int argc, char *argv[]){
    unsigned short port;
    int sock;
    struct sockaddr_in addr;
    struct sockaddr_in caddr;
    char buff[BUFSIZE], msg[BUFSIZE];
    int players = 0, pp = 0;
    char playerPlace[BUFSIZE];
    struct Player playersData[MAXPENDING] = {0};
    struct Job oni = {0}, p = {0};
    oni.job = 1;

    /*引数がなければ使用方法を表示して終了する */
    if (argc != 2) {
        fprintf(stderr, "Usage: %s <ポート番号>\n", argv[0]);
        exit(1);
    }

    /* 一つ目の引数:ボート番号 */
    port = atoi(argv[1]);

    sock = sock_create("udp"); /* ソケットを作成 (TCP) */
    if (sock < 0) return 1;

    /* アドレスを設定する */
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons(port);
    
    if(socket_bind(sock, &addr)) return 1; /* ボートに結びつける */
    
    srand((unsigned)time(NULL));
    oni.num = 0;
    p.num = 0;
    while(1){ /* Ctrl C が押されるまで受信する */
        //受信データ解析
        if(udprecv(sock, &caddr, buff)) return 1;
        if(strcmp(buff,"new") == 0){
            playersData[players].playerInfo.sin_family      = caddr.sin_family;
            playersData[players].playerInfo.sin_port        = caddr.sin_port;
            playersData[players].playerInfo.sin_addr.s_addr = caddr.sin_addr.s_addr;
            playersData[players].x = rand() % ((FIELD_BLOCK/2) -1);
            playersData[players].y = rand() % ((FIELD_BLOCK/2) -1);
            playersData[players].job = dec_job(players);
            if (playersData[players].job == oni.job) {
                xy_set((FIELD_BLOCK/2), (FIELD_BLOCK/2), &playersData[players]);
                playersData[players].jobNum = oni.num;
                sprintf(oni.place[playersData[players].jobNum], "%d,%d", playersData[players].x, playersData[players].y);
                msg[0] = '*';
                oni.num++;
            }
            else{
                playersData[players].jobNum = p.num;
                sprintf(p.place[playersData[players].jobNum], "%d,%d", playersData[players].x, playersData[players].y);
                msg[0] = 'o';
                p.num++;
            } 
            msg[1] = '\0';
            if(udpsend(sock, &playersData[players].playerInfo, msg)) return 1;
            players++;
            pp++;
        }
        
        for (int i = 0; i < players; i++){
            if(
                playersData[i].playerInfo.sin_addr.s_addr   == caddr.sin_addr.s_addr &&
                playersData[i].playerInfo.sin_port          == caddr.sin_port
            ){
                //printf("%s\n", buff);
                recv_data(buff, &playersData[i]);
                if (playersData[i].job == oni.job) {
                    sprintf(oni.place[playersData[i].jobNum], "%d,%d", playersData[i].x, playersData[i].y);
                }
                else{
                    sprintf(p.place[playersData[i].jobNum], "%d,%d", playersData[i].x, playersData[i].y);
                } 
            }
            
        }
        //勝敗判定
        for (int i = 0; i < players; i++) {
            sprintf(playerPlace, "%d,%d", playersData[i].x, playersData[i].y);
            if (playersData[i].job != oni.job) {
                for(int j = 0; j < p.num+1; j++){
                    if (strcmp(playerPlace, oni.place[j]) == 0){
                        sprintf(msg, "LOSE");
                        if(udpsend(sock, &playersData[i].playerInfo, msg)) return 1;
                        playersData[i].playerInfo.sin_port = 0;
                        playersData[i].x = -1;
                        playersData[i].y = -1;
                        sprintf(p.place[playersData[i].jobNum], "%d,%d", playersData[i].x, playersData[i].y);
                        pp-- ;
                        break;
                    }
                }
            } 
        }
        if(pp == oni.num){
            for (int i = 0; i < players; i++) {
                if (playersData[i].job == oni.job) {
                    sprintf(msg, "WIN!");
                    if(udpsend(sock, &playersData[i].playerInfo, msg)) return 1;
                    playersData[i].playerInfo.sin_port = 0;
                    pp-- ;
                }
            }
            break; //終了
        }
        //情報を送る
        for (int i = 0; i < players; i++) {
            if(
                playersData[i].playerInfo.sin_addr.s_addr   == caddr.sin_addr.s_addr &&
                playersData[i].playerInfo.sin_port          == caddr.sin_port
            ){
                sprintf(msg, "%d,%d", playersData[i].x, playersData[i].y);
                if(udpsend(sock, &playersData[i].playerInfo, msg)) return 1;
                sprintf(msg, "-1,-1 ");
                if (playersData[i].job == oni.job) {
                    for (int j = 0; j < p.num; j++){
                        if (strcmp(p.place[j], "-1,-1") != 0){
                            sprintf(msg, "%s%s ", msg, p.place[j]);
                        }
                    }
                }
                else{
                    for (int j = 0; j < oni.num; j++){
                        if (strcmp(oni.place[j], "-1,-1") != 0){
                            sprintf(msg, "%s%s ", msg, oni.place[j]);
                        }
                    }
                } 
                if(udpsend(sock, &playersData[i].playerInfo, msg)) return 1;
            }
        }
    }
    close(sock); /* step 6: ソケットを閉じる */
    return 0;
}
