"""Read-only local Chinese-CLIP ViT-B/16 inference. No model hub at runtime."""
from pathlib import Path
import numpy as np
from PIL import Image
import torch
import torch.nn.functional as F
from tokenizers import BertWordPieceTokenizer

ROOT = Path(__file__).resolve().parent

class Retriever:
    def __init__(self):
        from regions import Regions
        self.regions=Regions()
        torch.set_num_threads(4)
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        self.name = torch.cuda.get_device_name() if self.device=='cuda' else 'CPU'
        self.tokenizer = BertWordPieceTokenizer(str(ROOT/'models/vocab.txt'), lowercase=True)
        self.tokenizer.enable_truncation(max_length=52)
        self.tokenizer.enable_padding(length=52)
        state = torch.load(ROOT/'models/cn.bin',map_location='cpu',weights_only=True)['state_dict']
        self.w = {k.removeprefix('module.'):v.to(self.device,dtype=torch.float32)
                  for k,v in state.items() if isinstance(v,torch.Tensor)}
        if self.device=='cuda':
            torch.set_float32_matmul_precision('high')

    def norm(self,x,key,eps=1e-5):
        return F.layer_norm(x,(x.shape[-1],),self.w[key+'.weight'],self.w[key+'.bias'],eps)

    def lin(self,x,key):
        return F.linear(x,self.w[key+'.weight'],self.w[key+'.bias'])

    def attn(self,q,k,v,mask=None):
        b,t,d=q.shape
        heads=[x.reshape(b,t,12,d//12).transpose(1,2) for x in (q,k,v)]
        return F.scaled_dot_product_attention(*heads,attn_mask=mask).transpose(1,2).reshape(b,t,d)

    @torch.inference_mode()
    def text(self,queries):
        enc=self.tokenizer.encode_batch(queries)
        ids=torch.tensor([e.ids for e in enc],device=self.device)
        mask=ids.ne(0)[:,None,None,:]
        p='bert.embeddings.'
        x=self.w[p+'word_embeddings.weight'][ids]+self.w[p+'position_embeddings.weight'][:ids.shape[1]]+self.w[p+'token_type_embeddings.weight'][0]
        x=self.norm(x,p+'LayerNorm',1e-12)
        for i in range(12):
            p=f'bert.encoder.layer.{i}.'
            a=p+'attention.'
            y=self.attn(*(self.lin(x,a+'self.'+k) for k in ['query','key','value']),mask=mask)
            x=self.norm(x+self.lin(y,a+'output.dense'),a+'output.LayerNorm',1e-12)
            y=F.gelu(self.lin(x,p+'intermediate.dense'))
            x=self.norm(x+self.lin(y,p+'output.dense'),p+'output.LayerNorm',1e-12)
        return F.normalize(x[:,0]@self.w['text_projection']).cpu().numpy()

    @torch.inference_mode()
    def images(self,images):
        patches=[]; details=[]; extra=[]
        for im in images:
            crops,meta,upper=self.regions.views(im)
            extra.extend((len(details),k,c) for k,c in upper)
            patches.extend(crops)
            details.append(meta)
        base=self.visual(patches).reshape(len(images),4,-1)
        for info in details:info['hats']=[]
        if extra and (ROOT/'models/AI生成_帽型对照.png').is_file():
            if not hasattr(self,'hints'):
                ref=Image.open(ROOT/'models/AI生成_帽型对照.png').convert('RGB')
                tile=ref.width//6
                refs=[np.asarray(ref.resize((224,224),Image.Resampling.BICUBIC,box=(x+3,y+3,x+tile-3,y+tile-3))) for y in range(0,tile*6,tile) for x in range(0,tile*6,tile)]
                self.hints=np.concatenate([self.visual(refs[i:i+12]) for i in range(0,36,12)])
            sim=self.visual([c for i,k,c in extra])@self.hints.T
            for (i,k,c),scores in zip(extra,sim):
                groups=[scores[:6],scores[6:12],scores[12:18],scores[18:30],scores[30:]]
                a,b,d,bare,other=[float(np.sort(g)[-2:].mean()) for g in groups]
                values=[round(t-max(bare,other),4) for t in [a,b,d]]
                from regions import swatches
                cap=swatches(Image.fromarray(c).crop((38,0,186,147)))[1]
                details[i]['hats'].append([k,values,cap])
        return base,details

    @torch.inference_mode()
    def visual(self,patches):
        x=torch.from_numpy(np.stack(patches)).to(self.device).float()/255.
        x=(x-x.new_tensor([.48145466,.4578275,.40821073]))/x.new_tensor([.26862954,.26130258,.27577711])
        x=F.conv2d(x.permute(0,3,1,2),self.w['visual.conv1.weight'],stride=16).flatten(2).transpose(1,2)
        x=torch.cat([self.w['visual.class_embedding'].expand(len(x),1,-1),x],dim=1)
        x=self.norm(x+self.w['visual.positional_embedding'],'visual.ln_pre')
        for i in range(12):
            p=f'visual.transformer.resblocks.{i}.'
            y=self.norm(x,p+'ln_1')
            z=F.linear(y,self.w[p+'attn.in_proj_weight'],self.w[p+'attn.in_proj_bias'])
            x=x+self.lin(self.attn(*z.chunk(3,dim=-1)),p+'attn.out_proj')
            y=self.lin(self.norm(x,p+'ln_2'),p+'mlp.c_fc')
            x=x+self.lin(y*torch.sigmoid(y*1.702),p+'mlp.c_proj')
        x=self.norm(x[:,0],'visual.ln_post')@self.w['visual.proj']
        return F.normalize(x).cpu().numpy()

    def encode(self,q):
        from regions import prompts
        prompts_,weights=prompts(q)
        return weights @ self.text(prompts_)
