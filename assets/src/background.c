// The room around SteamVR's menus: 4096x2048, the whole sphere. All drawn here.
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
enum{W=4096,H=2048};static float p[H][W][3];
static double rnd(void){return rand()/(RAND_MAX+1.0);}
int main(void){
 static const float at[8]={-90,-35,-8,0,6,25,60,90},c[8][3]={{3,5,10},{5,8,16},{10,17,32},{20,36,62},{18,33,60},{10,18,38},{5,9,22},{4,6,16}};
 static const float L[3][7]={{0,4,1.0,16,16,44,70},{2.6,10,.8,20,34,18,62},{4.4,2,.7,12,8,38,52}};
 srand(3);
 for(int y=0;y<H;y++){float up=90-(y+.5f)/H*180;int i=0;while(i<6&&up>at[i+1])i++;float t=(up-at[i])/(at[i+1]-at[i]);t=t*t*(3-2*t);
  for(int x=0;x<W;x++){for(int k=0;k<3;k++)p[y][x][k]=c[i][k]+(c[i+1][k]-c[i][k])*t;
   for(int j=0;j<3;j++){float d=remainder(x*2*M_PI/W-M_PI-L[j][0],2*M_PI)/L[j][2],e=(up-L[j][1])/L[j][3],g=.75f*exp(-d*d-e*e);for(int k=0;k<3;k++)p[y][x][k]+=g*L[j][4+k];}}}
 for(int n=0;n<2600;n++){double z=rnd()*1.05-.05,sx=rnd()*W,up=asin(z)*180/M_PI,sy=(90-up)/180*H,l=fmin((pow(1-rnd(),-1/2.6)-1)*38+18,190),t=rnd()*2-1,s=.9+rnd()*.6,co=fmax(.12,cos(up*M_PI/180)),f=fmin(1,fmax(0,(up+2)/14));int kx=5/co+1;
  for(int y=sy-4;y<=sy+4;y++)if(y>=0&&y<H)for(int x=sx-kx;x<=sx+kx;x++){double a=(x-sx)*co,b=y-sy,g=l*f*exp(-(a*a+b*b)/(2*s*s));float*q=p[y][(x+W)%W];q[0]+=g*(1+.12*t);q[1]+=g;q[2]+=g*(1-.12*t);}}
 printf("P6\n%d %d\n255\n",W,H);
 for(int y=0;y<H;y++)for(int x=0;x<W;x++){float g=rnd()-.5;for(int k=0;k<3;k++){float v=p[y][x][k]+g*.7+(rnd()-.5)*.5+.5;putchar(v<0?0:v>255?255:(int)v);}}
}
