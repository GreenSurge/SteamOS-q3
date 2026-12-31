// reads "eye ch ax x y up" edges; numbers them outwards from the middle with a growing polynomial; then checks and writes a table
#include <cstdio>
#include <cmath>
#include <vector>
#include <algorithm>
#include <cstring>
using namespace std; struct E{int ax;double x,y;int up;}; 
static bool solve(vector<vector<double>>A,vector<double>b,vector<double>&o){int n=b.size();for(int i=0;i<n;i++){int k=i;for(int r=i;r<n;r++)if(fabs(A[r][i])>fabs(A[k][i]))k=r;swap(A[i],A[k]);swap(b[i],b[k]);if(fabs(A[i][i])<1e-14)return false;for(int r=i+1;r<n;r++){double f=A[r][i]/A[i][i];for(int c=i;c<n;c++)A[r][c]-=f*A[i][c];b[r]-=f*b[i];}}o.assign(n,0);for(int i=n-1;i>=0;i--){double s=b[i];for(int c=i+1;c<n;c++)s-=A[i][c]*o[c];o[i]=s/A[i][i];}return true;}
static const double LA[11]={1.0,1.048,1.1061,1.1757,1.2621,1.3728,1.5371,1.7883,2.0173,2.2049,2.3636};
// the lens numbers of quest3/src/lens.h, for the shape outside Meta's picture
static void old3(int e,double px,double py,double*o){double F=.0301937/(.0430344/2064),dx=1031.5-px,dy=1103.5-py,S=.35836795,C=.93358043,dn=e?-S:S,x=(dx*-C+dy*dn+(e?147:-147))/F,y=(dy*-C-dx*dn)/F,r2=x*x+y*y,k;
 if(r2>=1)k=LA[10]+(r2-1)*1.4;else{double a=r2*10;int i=min(9,(int)a);a-=i;double f=LA[i],t=LA[i+1],l=i?(t-LA[i-1])/2:t-f,r=i<9?(LA[i+2]-f)/2:t-f,b=1-a;k=(f*(1+2*a)+l*a)*b*b+(t*(1+2*b)-r*b)*a*a;}o[0]=x*k;o[1]=-y*k;}
int main(int c,char**v){int eye,ch,ax,up;double x,y;vector<E>all[2][3];FILE*f=fopen(v[1],"r");while(fscanf(f,"%d %d %d %lf %lf %d",&eye,&ch,&ax,&x,&y,&up)==6)all[eye][ch].push_back({ax,x,y,up});fclose(f);
 for(eye=0;eye<2;eye++)for(ch=0;ch<3;ch++){auto&P=all[eye][ch];double cx=eye?939:1126,cy=eye?952:964,S=1300,th=(eye?21:-21)*M_PI/180;
  // polynomial pixel -> tangent, degree grows with the radius
  vector<double>co[2];int deg=1;auto basis=[&](double X,double Y,int D,vector<double>&b){b.clear();double u=(X-cx)/S,w=(cy-Y)/S;for(int i=0;i<=D;i++)for(int j=0;i+j<=D;j++)b.push_back(pow(u,i)*pow(w,j));};
  double per=.0301937/(.0430344/2064);co[0]={0,-sin(th)*S/per,cos(th)*S/per};co[1]={0,cos(th)*S/per,sin(th)*S/per};vector<double>b;
  auto ev=[&](int a,double X,double Y,int D){basis(X,Y,D,b);double s=0;for(size_t i=0;i<b.size();i++)s+=b[i]*co[a][i];return s;};
  double rms=0,worst=0;int used=0;
  for(double R=220;R<1700;R+=40){int D=R<300?2:R<420?3:R<560?5:R<760?7:R<1000?9:11;double r2=0;int n2=0;vector<double>nc[2];used=0;worst=0;
   for(int a=0;a<2;a++){int n=(D+1)*(D+2)/2;vector<vector<double>>A(n,vector<double>(n));vector<double>B(n);
    for(auto&e:P){if(e.ax!=a||hypot(e.x-cx,e.y-cy)>R)continue;double t=ev(a,e.x,e.y,deg);double k=round(t/.05)*.05;if(fabs(t-k)>.02)continue;vector<double>q;basis(e.x,e.y,D,q);for(int i=0;i<n;i++){B[i]+=q[i]*k;for(int j=0;j<n;j++)A[i][j]+=q[i]*q[j];}}
    for(int i=0;i<n;i++)A[i][i]+=1e-11;if(!solve(A,B,nc[a])){printf("singular\n");return 1;}}
   co[0]=nc[0];co[1]=nc[1];deg=D;}
  int lost=0;for(auto&e:P){double t=ev(e.ax,e.x,e.y,deg),k=round(t/.05)*.05,d=t-k;if(fabs(d)>.012)lost++;else{rms+=d*d;used++;worst=max(worst,fabs(d));}}
  double wx=0,wy=0;{double X=cx,Y=cy;for(int i=0;i<30;i++){double tx=ev(0,X,Y,deg),ty=ev(1,X,Y,deg);double gx=(ev(0,X+1,Y,deg)-tx),gy=(ev(0,X,Y+1,deg)-tx),hx=(ev(1,X+1,Y,deg)-ty),hy=(ev(1,X,Y+1,deg)-ty),dt=gx*hy-gy*hx;X-=(tx*hy-ty*gy)/dt;Y-=(gx*ty-hx*tx)/dt;}wx=X;wy=Y;
   double gx=(ev(0,X+1,Y,deg)-ev(0,X-1,Y,deg))/2,gy=-(ev(0,X,Y+1,deg)-ev(0,X,Y-1,deg))/2,hx=(ev(1,X+1,Y,deg)-ev(1,X-1,Y,deg))/2,hy=-(ev(1,X,Y+1,deg)-ev(1,X,Y-1,deg))/2;
   printf("eye %d colour %d: edges %zu, fit %d, not fitted %d, rms %.5f tan; straight ahead at pixel %.2f %.2f; px per tan there x %.1f y %.1f; turn from x %.3f from y %.3f deg\n",eye,ch,P.size(),used,lost,sqrt(rms/used),wx,wy,1/hypot(gx,gy),1/hypot(hx,hy),atan2(-gy,gx)*180/M_PI,atan2(hx,hy)*180/M_PI);}
  if(ch==1){ // table for the driver: at every point of its 97 x 97 mesh the direction Meta shows there (right, up)
   static float M[2][97][97][2];static double edge[2][360];for(auto&e:P){int g=(int)((atan2(cy-e.y,e.x-cx)+M_PI)*180/M_PI)%360;double r=hypot(e.x-cx,e.y-cy);for(int j=-3;j<=3;j++){int h=(g+j+360)%360;edge[eye][h]=max(edge[eye][h],r);}}
   auto at=[&](double X,double Y,double*o){double r=hypot(X-cx,Y-cy);int g=(int)((atan2(cy-Y,X-cx)+M_PI)*180/M_PI)%360;double m=edge[eye][g]*.985;if(r<=m){o[0]=ev(0,X,Y,deg);o[1]=ev(1,X,Y,deg);return;}double k=m/r,p[2],z[2];old3(eye,X,Y,p);old3(eye,cx+(X-cx)*k,cy+(Y-cy)*k,z);for(int a=0;a<2;a++)o[a]=p[a]+ev(a,cx+(X-cx)*k,cy+(Y-cy)*k,deg)-z[a];};
   for(int j=0;j<97;j++)for(int i=0;i<97;i++){double o[2];at(2064*(1-i/96.)-.5,2208*(1-j/96.)-.5,o);M[eye][j][i][0]=o[0];M[eye][j][i][1]=o[1];}
   double w=0,q=0;int n=0;for(auto&e:P){double u=(1-(e.x+.5)/2064)*96,h=(1-(e.y+.5)/2208)*96;int i=min(95,(int)u),j=min(95,(int)h);u-=i;h-=j;double t=(M[eye][j][i][e.ax]*(1-u)+M[eye][j][i+1][e.ax]*u)*(1-h)+(M[eye][j+1][i][e.ax]*(1-u)+M[eye][j+1][i+1][e.ax]*u)*h,k=ev(e.ax,e.x,e.y,deg);k=round(k/.05)*.05;w=max(w,fabs(t-k));q+=(t-k)*(t-k);n++;}
   printf("  table: rms %.5f, worst %.5f tan against %d edges\n",sqrt(q/n),w,n);
   if(eye){FILE*g=fopen("lens-new.map","wb");int hd[2]={0x504d3351,97};fwrite(hd,4,2,g);fwrite(M,1,sizeof M,g);fclose(g);}}
  char n[64];sprintf(n,"numbered-%d-%d.txt",eye,ch);f=fopen(n,"w");for(auto&e:P){double t=ev(e.ax,e.x,e.y,deg),k=round(t/.05)*.05;if(fabs(t-k)<=.012)fprintf(f,"%d %.3f %.3f %.2f\n",e.ax,e.x,e.y,k);}fclose(f);
 }}
