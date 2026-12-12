import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
plt.rcParams["font.family"]="Liberation Serif"
fig,ax=plt.subplots(figsize=(10,4.6),dpi=200); ax.set_xlim(0,100); ax.set_ylim(0,46); ax.axis("off")
def box(x,y,w,h,t,fc):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.4,rounding_size=1.2",fc=fc,ec="#333",lw=1))
    ax.text(x+w/2,y+h/2,t,ha="center",va="center",fontsize=10.5)
def arr(a,b):
    ax.add_patch(FancyArrowPatch(a,b,arrowstyle="-|>",mutation_scale=12,lw=1.1,color="#333"))
off="#e8f0fb"; on="#fdf1e3"; db="#e6f4ea"
ax.text(1,43,"Luồng nạp dữ liệu (offline)",fontsize=11,weight="bold")
ax.text(1,20,"Luồng trả lời (online)",fontsize=11,weight="bold")
W,H=17,8
box(2,31,W,H,"Tài liệu\n(báo cáo SEC)",off); box(25,31,W,H,"Chia đoạn\n(chunking)",off)
box(48,31,W,H,"Embedding\nđoạn văn",off); box(72,31,24,H,"Cơ sở dữ liệu vector\n(Qdrant) + metadata",db)
arr((19.8,35),(24.2,35)); arr((42.8,35),(47.2,35)); arr((65.8,35),(71.2,35))
box(2,8,13,H,"Câu hỏi",on); box(19,8,15,H,"Embedding\ncâu hỏi",on)
box(38,8,18,H,"Truy xuất top-k\n(hybrid, lọc,\nxếp hạng lại)",on)
box(60,8,17,H,"Prompt\n(câu hỏi + đoạn\n+ chỉ dẫn)",on); box(81,8,15,H,"LLM\n→ trả lời\ncó trích nguồn",on)
arr((15.8,12),(18.2,12)); arr((34.8,12),(37.2,12)); arr((56.8,12),(59.2,12)); arr((77.8,12),(80.2,12))
arr((84,30.2),(50,16.8))
ax.text(70,23.5,"tìm đoạn gần nhất",fontsize=9.5,style="italic")
fig.savefig("hinh_2_1_kien_truc_rag.png",bbox_inches="tight",facecolor="white")
