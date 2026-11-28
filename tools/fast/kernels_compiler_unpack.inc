/* Complete bounded LZ4 copies, including exact partial-output failures.
 * Potential scratch/output aliasing keeps the sequenced source algorithm. */
I k_compiler_auto_native_unpack(I p,I n,I out,I cap){
  I input=arena+1048576;
  if(cap<0||(U)out-(U)input<1048576UL||(U)input-(U)out<(U)cap)
    return compiler_source_unpack(p,n,out,cap);
  I total=sov_native_b64(p,n,input,1048576);
  if(total<0)return -1;
  I i=0,o=0;
  while(i<total){
    B token=r8(input,i++);
    I literal=token>>4;
    if(literal==15){
      B more;
      do{
        if(i>=total)return -1;
        more=r8(input,i++);literal+=more;
      }while(more==255);
    }
    if(literal>total-i||literal>cap-o)return -1;
    while(literal>=16){
      *(V16*)(out+o)=*(const V16*)(input+i);
      i+=16;o+=16;literal-=16;
    }
    if(literal>=8){w64(out,o,r64(input,i));i+=8;o+=8;literal-=8;}
    if(literal>=4){w32(out,o,r32(input,i));i+=4;o+=4;literal-=4;}
    while(literal-- >0)*(B*)(out+o++)=r8(input,i++);
    if(i==total)return o;
    if(total-i<2)return -1;
    I distance=r8(input,i)+(r8(input,i+1)<<8);i+=2;
    if(distance==0||distance>o)return -1;
    I count=(token&15)+4;
    if((token&15)==15){
      B more;
      do{
        if(i>=total)return -1;
        more=r8(input,i++);count+=more;
      }while(more==255);
    }
    if(count>cap-o)return -1;
    if(count>=8&&(distance==1||distance==2||distance==4)){
      U word;
      if(distance==1)word=(U)r8(out,o-1)*72340172838076673UL;
      else if(distance==2)word=(U)*(const AH*)(out+o-2)*281479271743489UL;
      else{word=r32(out,o-4);word|=word<<32;}
      while(count>=8){w64(out,o,word);o+=8;count-=8;}
    }
    if(distance>=16){
      while(count>=16){
        *(V16*)(out+o)=*(const V16*)(out+o-distance);
        o+=16;count-=16;
      }
    }
    if(distance>=8){
      while(count>=8){w64(out,o,r64(out,o-distance));o+=8;count-=8;}
    }
    if(distance>=4){
      while(count>=4){w32(out,o,r32(out,o-distance));o+=4;count-=4;}
    }
    while(count-- >0){*(B*)(out+o)=r8(out,o-distance);++o;}
  }
  return o;
}
