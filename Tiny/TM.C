/****************************************************/
/* File: tm.c                                       */
/* The TM ("Tiny Machine") computer                 */
/* Compiler Construction: Principles and Practice   */
/* Kenneth C. Louden                                */
/****************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <math.h>
#include <limits.h>
#include <errno.h>

#ifndef TRUE
#define TRUE 1
#endif
#ifndef FALSE
#define FALSE 0
#endif

/******* const *******/
#define   IADDR_SIZE  65536 /* increase for large programs */
#define   DADDR_SIZE  65536 /* increase for large programs */
#define   NO_REGS 8
#define   PC_REG  7

#define   LINESIZE  16384
#define STRING_LIMIT 4096
#define STRING_SLOTS 4096
#define   WORDSIZE  20

/******* type  *******/

typedef enum {
   opclRR,     /* reg operands r,s,t */
   opclRM,     /* reg r, mem d+s */
   opclRA      /* reg r, int d+s */
   } OPCLASS;

typedef enum {
   /* RR instructions */
   opHALT,    /* RR     halt, operands are ignored */
   opIN,      /* RR     read into reg(r); s and t are ignored */
   opOUT,     /* RR     write from reg(r), s and t are ignored */
   opADD,    /* RR     reg(r) = reg(s)+reg(t) */
   opSUB,    /* RR     reg(r) = reg(s)-reg(t) */
   opMUL,    /* RR     reg(r) = reg(s)*reg(t) */
   opDIV,    /* RR     reg(r) = reg(s)/reg(t) */
   opINF,
   opOUTF,
   opADDF,
   opSUBF,
   opMULF,
   opDIVF,
   opITF,
   opMOD, opCMPI, opCMPF, opOUTC, opERR,
   opINS, opOUTS, opCATS, opCMPS,
   opRRLim,   /* limit of RR opcodes */

   /* RM instructions */
   opLD,      /* RM     reg(r) = mem(d+reg(s)) */
   opST, 
   opLDF,
   opSTF, opLDS, opSTS,   /* RM     mem(d+reg(s)) = reg(r) */
   opRMLim,   /* Limit of RM opcodes */

   /* RA instructions */
   opLDA,     /* RA     reg(r) = d+reg(s) */
   opLDC,     /* RA     reg(r) = d ; reg(s) is ignored */
   opLDCF, opLDCS,
   opJLT,     /* RA     if reg(r)<0 then reg(7) = d+reg(s) */
   opJLE,     /* RA     if reg(r)<=0 then reg(7) = d+reg(s) */
   opJGT,     /* RA     if reg(r)>0 then reg(7) = d+reg(s) */
   opJGE,     /* RA     if reg(r)>=0 then reg(7) = d+reg(s) */
   opJEQ,     /* RA     if reg(r)==0 then reg(7) = d+reg(s) */
   opJNE,     /* RA     if reg(r)!=0 then reg(7) = d+reg(s) */
   opRALim    /* Limit of RA opcodes */
   } OPCODE;

typedef enum {
   srOKAY,
   srHALT,
   srIMEM_ERR,
   srDMEM_ERR,
   srZERODIVIDE, srOVERFLOW, srINPUT, srDOMAIN, srLIMIT, srSTRING_LIMIT, srSTRING_MEMORY
   } STEPRESULT;

typedef struct {
      int iop  ;
      int iarg1  ;
      int iarg2  ;
      int iarg3  ;
      double farg;
      char *sarg;
   } INSTRUCTION;

/******** vars ********/
int iloc = 0 ;
int dloc = 0 ;
int traceflag = FALSE;
int icountflag = FALSE;

INSTRUCTION iMem [IADDR_SIZE];
int dMem [DADDR_SIZE];
int reg [NO_REGS];
double fReg [NO_REGS];
double fMem [DADDR_SIZE];

/* Immutable UTF-8 strings. Handles live in a separate register/memory bank.
 * Mark/sweep reclaims unreachable values; assignment has value semantics. */
int sReg[NO_REGS];
int sMem[DADDR_SIZE];
static char *string_pool[STRING_SLOTS];

static const char *string_value(int handle)
{
  return handle > 0 && handle < STRING_SLOTS && string_pool[handle]
      ? string_pool[handle] : "";
}

static void reset_strings(void)
{
  int i;
  for (i = 1; i < STRING_SLOTS; i++) { free(string_pool[i]); string_pool[i] = NULL; }
  memset(sReg, 0, sizeof(sReg));
  memset(sMem, 0, sizeof(sMem));
}

static void collect_strings(void)
{
  unsigned char marked[STRING_SLOTS] = {0};
  int i, handle;
  for (i = 0; i < NO_REGS; i++) {
    handle = sReg[i]; if (handle > 0 && handle < STRING_SLOTS) marked[handle] = 1;
  }
  for (i = 0; i < DADDR_SIZE; i++) {
    handle = sMem[i]; if (handle > 0 && handle < STRING_SLOTS) marked[handle] = 1;
  }
  for (i = 1; i < STRING_SLOTS; i++) {
    if (!marked[i]) { free(string_pool[i]); string_pool[i] = NULL; }
  }
}

static int store_string(const char *text)
{
  size_t length = strlen(text);
  int i, slot = 0;
  if (length > STRING_LIMIT) return -1;
  if (!length) return 0;
  for (i = 1; i < STRING_SLOTS; i++) {
    if (string_pool[i]) { if (!strcmp(string_pool[i], text)) return i; }
    else if (!slot) slot = i;
  }
  if (!slot) {
    collect_strings();
    for (i = 1; i < STRING_SLOTS; i++) if (!string_pool[i]) { slot = i; break; }
  }
  if (!slot) return -2;
  string_pool[slot] = malloc(length + 1);
  if (!string_pool[slot]) return -2;
  memcpy(string_pool[slot], text, length + 1);
  return slot;
}


/* Returns 1 for a line (including empty), 0 for EOF, -1 for size, -2 for NUL. */
static int read_string_line(char *text, size_t capacity)
{
  size_t length = 0;
  int c = EOF, too_long = FALSE, invalid = FALSE, any = FALSE;
  while ((c = fgetc(stdin)) != EOF && c != '\n') {
    any = TRUE;
    if (!c) invalid = TRUE;
    if (length < capacity) text[length++] = (char)c;
    else too_long = TRUE;
  }
  if (c == EOF && !any) return 0;
  if (length && text[length-1] == '\r') length--;
  text[length] = '\0';
  if (too_long) return -1;
  if (invalid) return -2;
  return 1;
}

static int hex_digit(unsigned char c)
{
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

static void json_string(FILE *file, const char *text)
{
  const unsigned char *c = (const unsigned char *)text;
  fputc('"', file);
  for (; *c; c++) {
    if (*c == '"' || *c == '\\') { fputc('\\', file); fputc(*c, file); }
    else if (*c < 32) fprintf(file, "\\u%04x", *c);
    else fputc(*c, file);
  }
  fputc('"', file);
}


char * opCodeTab[] = {
    "HALT", "IN", "OUT", "ADD", "SUB", "MUL", "DIV",
    "INF", "OUTF", "ADDF", "SUBF", "MULF", "DIVF",
    "ITF", "MOD", "CMPI", "CMPF", "OUTC", "ERR", "INS", "OUTS", "CATS", "CMPS", "????",

    "LD", "ST", "LDF", "STF", "LDS", "STS", "????",

    "LDA", "LDC", "LDCF", "LDCS", "JLT", "JLE", "JGT",
    "JGE", "JEQ", "JNE", "????"
};

char * stepResultTab[]
        = {"OK","Halted","Instruction Memory Fault",
           "Data Memory Fault","Division by 0", "Integer/real overflow", "Input ended or invalid", "Invalid exponent", "Instruction limit exceeded", "String length limit exceeded", "String memory exhausted"
          };

char pgmName[4096];
int runtime_error = FALSE;
/* IDE: stdout contains program output, stderr carries framed JSON events. */
int ide_mode = FALSE;
FILE *pgm  ;

char in_Line[LINESIZE] ;
int lineLen ;
int inCol  ;
int num  ;
char word[WORDSIZE] ;
char ch  ;
int done  ;

/********************************************/
int opClass( int c )
{ if      ( c <= opRRLim) return ( opclRR );
  else if ( c <= opRMLim) return ( opclRM );
  else                    return ( opclRA );
} /* opClass */

/********************************************/
void writeInstruction ( int loc )
{ printf( "%5d: ", loc) ;
  if ( (loc >= 0) && (loc < IADDR_SIZE) )
  { printf("%6s%3d,", opCodeTab[iMem[loc].iop], iMem[loc].iarg1);
    if (iMem[loc].iop == opLDCS) {
      const unsigned char *c = (const unsigned char *)(iMem[loc].sarg ? iMem[loc].sarg : "");
      if (!*c) putchar('-');
      else for (; *c; c++) printf("%02x", *c);
      printf("(0)\n");
      return;
    }
    if (iMem[loc].iop == opLDCF)
    {
      printf(
        "%.17g(%d)\n",
        iMem[loc].farg,
        iMem[loc].iarg3
      );
      return;
    }
    switch ( opClass(iMem[loc].iop) )
    { case opclRR: printf("%1d,%1d", iMem[loc].iarg2, iMem[loc].iarg3);
                   break;
      case opclRM:
      case opclRA: printf("%3d(%1d)", iMem[loc].iarg2, iMem[loc].iarg3);
                   break;
    }
    printf ("\n") ;
  }
} /* writeInstruction */

/********************************************/
void getCh (void)
{ if (++inCol < lineLen)
  ch = in_Line[inCol] ;
  else ch = ' ' ;
} /* getCh */

/********************************************/
int nonBlank (void)
{ while ((inCol < lineLen)
         && (in_Line[inCol] == ' ') )
    inCol++ ;
  if (inCol < lineLen)
  { ch = in_Line[inCol] ;
    return TRUE ; }
  else
  { ch = ' ' ;
    return FALSE ; }
} /* nonBlank */

/********************************************/
int getNum(void)
{
  char *end;
  long value;
  if (!nonBlank()) return FALSE;
  errno = 0;
  value = strtol(in_Line + inCol, &end, 10);
  if (end == in_Line + inCol || errno || value < INT_MIN || value > INT_MAX) return FALSE;
  num = (int)value;
  inCol = (int)(end - in_Line);
  ch = inCol < lineLen ? in_Line[inCol] : ' ';
  return TRUE;
} /* getNum */

/********************************************/
int getWord (void)
{ int temp = FALSE;
  int length = 0;
  if (nonBlank ())
  { while (isalnum(ch))
    { if (length < WORDSIZE-1) word [length++] =  ch ;
      getCh() ;
    }
    word[length] = '\0';
    temp = (length != 0);
  }
  return temp;
} /* getWord */

/********************************************/
int skipCh ( char c  )
{ int temp = FALSE;
  if ( nonBlank() && (ch == c) )
  { getCh();
    temp = TRUE;
  }
  return temp;
} /* skipCh */

/********************************************/
int atEOL(void)
{ return ( ! nonBlank ());
} /* atEOL */

/********************************************/
int error( char * msg, int lineNo, int instNo)
{ printf("Line %d",lineNo);
  if (instNo >= 0) printf(" (Instruction %d)",instNo);
  printf("   %s\n",msg);
  return FALSE;
} /* error */

/********************************************/
int readInstructions (void)
{ OPCODE op;
  int arg1, arg2, arg3;
  int loc, regNo, lineNo;
    double constante_real;
  int leidos, consumidos;
  char hex[STRING_LIMIT * 2 + 1];
  size_t length, j;
  int high, low;
  for (regNo = 0; regNo < NO_REGS; regNo++)
  {
    reg[regNo] = 0;
    fReg[regNo] = 0.0;
  }
  for (loc = 0; loc < DADDR_SIZE; loc++)
  {
    dMem[loc] = 0;
    fMem[loc] = 0.0;
  }
  reset_strings();
  dMem[0] = DADDR_SIZE - 1;
  for (loc = 0 ; loc < IADDR_SIZE ; loc++)
  { iMem[loc].iop = opHALT ;
    iMem[loc].iarg1 = 0 ;
    iMem[loc].iarg2 = 0 ;
    iMem[loc].iarg3 = 0 ;
  }
  lineNo = 0 ;
  while (fgets(in_Line, LINESIZE, pgm) != NULL)
  {
    inCol = 0 ; 
    lineNo++;
    lineLen = strlen(in_Line)-1 ;
    if (in_Line[lineLen]=='\n') in_Line[lineLen] = '\0' ;
    else in_Line[++lineLen] = '\0';
    if ( (nonBlank()) && (in_Line[inCol] != '*') )
    { if (! getNum())
        return error("Bad location", lineNo,-1);
      loc = num;
      if (loc < 0 || loc >= IADDR_SIZE)
        return error("Location too large",lineNo,loc);
      if (! skipCh(':'))
        return error("Missing colon", lineNo,loc);
      if (! getWord ())
        return error("Missing opcode", lineNo,loc);
      op = opHALT ;
      while ((op < opRALim)
             && (strcmp(opCodeTab[op], word) != 0) )
          op++ ;
      if (strcmp(opCodeTab[op], word) != 0)
          return error("Illegal opcode", lineNo,loc);
      if (op == opLDCS)
      {
        consumidos = 0;
        leidos = sscanf(in_Line + inCol, " %d , %8192[0-9a-fA-F-] ( %d ) %n", &arg1, hex, &arg3, &consumidos);
        if (leidos != 3 || !consumidos || arg1 < 0 || arg1 >= NO_REGS || arg3 != 0)
          return error("Bad LDCS format", lineNo, loc);
        length = !strcmp(hex, "-") ? 0 : strlen(hex);
        if (length % 2 || length > STRING_LIMIT * 2)
          return error("Invalid string constant", lineNo, loc);
        free(iMem[loc].sarg);
        iMem[loc].sarg = malloc(length / 2 + 1);
        if (!iMem[loc].sarg) return error("String memory exhausted", lineNo, loc);
        for (j = 0; j < length; j += 2) {
          high = hex_digit((unsigned char)hex[j]); low = hex_digit((unsigned char)hex[j+1]);
          if (high < 0 || low < 0 || !(high * 16 + low)) return error("Invalid string constant", lineNo, loc);
          iMem[loc].sarg[j/2] = (char)(high * 16 + low);
        }
        iMem[loc].sarg[length/2] = '\0';
        iMem[loc].iop = op; iMem[loc].iarg1 = arg1; iMem[loc].iarg2 = 0; iMem[loc].iarg3 = 0;
        continue;
      }
      if (op == opLDCF)
      {
        consumidos = 0;

        leidos = sscanf(
          in_Line + inCol,
          " %d , %lf ( %d ) %n",
          &arg1,
          &constante_real,
          &arg3,
          &consumidos
        );

        if (leidos != 3 || consumidos == 0 || !isfinite(constante_real))
          return error("Bad LDCF format", lineNo, loc);

        if (arg1 < 0 || arg1 >= NO_REGS)
          return error("Bad destination register", lineNo, loc);

        if (arg3 != 0)
          return error("LDCF requires base 0", lineNo, loc);

        iMem[loc].iop = op;
        iMem[loc].iarg1 = arg1;
        iMem[loc].iarg2 = 0;
        iMem[loc].iarg3 = arg3;
        iMem[loc].farg = constante_real;

        continue;
      }
      switch ( opClass(op) )
      { case opclRR :
        /***********************************/
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS) )
            return error("Bad first register", lineNo,loc);
        arg1 = num;
        if ( ! skipCh(','))
            return error("Missing comma", lineNo, loc);
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS) )
            return error("Bad second register", lineNo, loc);
        arg2 = num;
        if ( ! skipCh(',')) 
            return error("Missing comma", lineNo,loc);
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS) )
            return error("Bad third register", lineNo,loc);
        arg3 = num;
        break;

        case opclRM :
        case opclRA :
        /***********************************/
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS) )
            return error("Bad first register", lineNo,loc);
        arg1 = num;
        if ( ! skipCh(','))
            return error("Missing comma", lineNo,loc);
        if (! getNum ())
            return error("Bad displacement", lineNo,loc);
        arg2 = num;
        if ( ! skipCh('(') && ! skipCh(',') )
            return error("Missing LParen", lineNo,loc);
        if ( (! getNum ()) || (num < 0) || (num >= NO_REGS))
            return error("Bad second register", lineNo,loc);
        arg3 = num;
        break;
        }
      iMem[loc].iop = op;
      iMem[loc].iarg1 = arg1;
      iMem[loc].iarg2 = arg2;
      iMem[loc].iarg3 = arg3;
    }
  }
  return TRUE;
} /* readInstructions */


/********************************************/
STEPRESULT stepTM (void)
{ INSTRUCTION currentinstruction  ;
  int pc  ;
  int r=0,s=0,t=0,m=0;
  long long address;
  int ok ;
  double entrada_real;
  char sobrante;
  int handle;
  char joined[STRING_LIMIT + 1];
  size_t left_length, right_length;
  const char *left, *right;

  pc = reg[PC_REG] ;
  if ( (pc < 0) || (pc >= IADDR_SIZE)  )
      return srIMEM_ERR ;
  reg[PC_REG] = pc + 1 ;
  currentinstruction = iMem[ pc ] ;
  switch (opClass(currentinstruction.iop) )
  { case opclRR :
    /***********************************/
      r = currentinstruction.iarg1 ;
      s = currentinstruction.iarg2 ;
      t = currentinstruction.iarg3 ;
      break;

    case opclRM :
    /***********************************/
      r = currentinstruction.iarg1 ;
      s = currentinstruction.iarg3 ;
      address = (long long)currentinstruction.iarg2 + reg[s];
      if (address < INT_MIN || address > INT_MAX) return srDMEM_ERR;
      m = (int)address;
      if ( (m < 0) || (m >= DADDR_SIZE))
         return srDMEM_ERR ;
      break;

    case opclRA :
    /***********************************/
      r = currentinstruction.iarg1 ;
      s = currentinstruction.iarg3 ;
      if (currentinstruction.iop == opLDC || currentinstruction.iop == opLDCF || currentinstruction.iop == opLDCS) break;
      address = (long long)currentinstruction.iarg2 + reg[s];
      if (address < INT_MIN || address > INT_MAX) return srDMEM_ERR;
      m = (int)address;
      break;
  } /* case */

  switch ( currentinstruction.iop)
  { /* RR instructions */
    case opHALT :
    /***********************************/
      if (ide_mode) fprintf(stderr, "@TM {\"event\":\"halt\",\"opcode\":\"HALT\"}\n");
      else printf("HALT: %1d,%1d,%1d\n",r,s,t);
      return srHALT ;
      /* break; */

    case opIN:
      if (ide_mode) fprintf(stderr, "@TM {\"event\":\"input\",\"type\":\"int\",\"opcode\":\"IN\"}\n");
      else printf("Enter value for IN instruction: ");
      fflush(stdout);
      if (!fgets(in_Line, LINESIZE, stdin)) return srINPUT;
      {
        char *end; long value;
        errno = 0; value = strtol(in_Line, &end, 10);
        if (end == in_Line) return srINPUT;
        while (isspace((unsigned char)*end)) end++;
        if (*end || errno || value < INT_MIN || value > INT_MAX) return srINPUT;
        reg[r] = (int)value;
        if (ide_mode) fprintf(stderr, "@TM {\"event\":\"running\"}\n");
      }
      break;

    case opOUT :  
      if (ide_mode) {
        printf("%d\n", reg[r]);
        fprintf(stderr, "@TM {\"event\":\"output\",\"opcode\":\"OUT\",\"value\":%d}\n", reg[r]);
      } else printf("OUT instruction prints: %d\n", reg[r]);
      break;
    case opADD : if (__builtin_add_overflow(reg[s], reg[t], &reg[r])) return srOVERFLOW; break;
    case opSUB : if (__builtin_sub_overflow(reg[s], reg[t], &reg[r])) return srOVERFLOW; break;
    case opMUL : if (__builtin_mul_overflow(reg[s], reg[t], &reg[r])) return srOVERFLOW; break;

    case opDIV :
    /***********************************/
      if (reg[s] == INT_MIN && reg[t] == -1) return srOVERFLOW;
      if ( reg[t] != 0 ) reg[r] = reg[s] / reg[t];
      else return srZERODIVIDE ;
      break;

    /*************** RM instructions ********************/
    case opLD :    reg[r] = dMem[m] ;  break;
    case opST :    dMem[m] = reg[r] ;  break;

    /*************** RA instructions ********************/
    case opLDA :    reg[r] = m ; break;
    case opLDC :    reg[r] = currentinstruction.iarg2 ;   break;
    case opLDCF:    fReg[r] = currentinstruction.farg; break;
    case opJLT :    if ( reg[r] <  0 ) reg[PC_REG] = m ; break;
    case opJLE :    if ( reg[r] <=  0 ) reg[PC_REG] = m ; break;
    case opJGT :    if ( reg[r] >  0 ) reg[PC_REG] = m ; break;
    case opJGE :    if ( reg[r] >=  0 ) reg[PC_REG] = m ; break;
    case opJEQ :    if ( reg[r] == 0 ) reg[PC_REG] = m ; break;
    case opJNE :    if ( reg[r] != 0 ) reg[PC_REG] = m ; break;
    case opINF:
      if (ide_mode) fprintf(stderr, "@TM {\"event\":\"input\",\"type\":\"float\",\"opcode\":\"INF\"}\n");
      else printf("Enter value for INF instruction: ");
      fflush(stdout);
      if (!fgets(in_Line, LINESIZE, stdin)) return srINPUT;
      ok = sscanf(in_Line, "%lf %c", &entrada_real, &sobrante) == 1;
      if (!ok || !isfinite(entrada_real)) return srINPUT;
      fReg[r] = entrada_real;
      if (ide_mode) fprintf(stderr, "@TM {\"event\":\"running\"}\n");
      break;

    case opOUTF:
      if (ide_mode) {
        printf("%.10g\n", fReg[r]);
        fprintf(stderr, "@TM {\"event\":\"output\",\"opcode\":\"OUTF\",\"value\":%.10g}\n", fReg[r]);
      } else printf("OUTF instruction prints: %.10g\n", fReg[r]);
      break;

    case opADDF:
      fReg[r] = fReg[s] + fReg[t];
      if (!isfinite(fReg[r])) return srOVERFLOW;
      break;

    case opSUBF:
      fReg[r] = fReg[s] - fReg[t];
      if (!isfinite(fReg[r])) return srOVERFLOW;
      break;

    case opMULF:
      fReg[r] = fReg[s] * fReg[t];
      if (!isfinite(fReg[r])) return srOVERFLOW;
      break;

    case opDIVF:
      if (fReg[t] == 0.0)
        return srZERODIVIDE;

      fReg[r] = fReg[s] / fReg[t];
      if (!isfinite(fReg[r])) return srOVERFLOW;
      break;
    case opITF:
      fReg[r] = (double) reg[s];
      break;

    case opLDF:
      fReg[r] = fMem[m];
      break;

    case opSTF:
      fMem[m] = fReg[r];
      break;
    case opMOD:
      if (!reg[t]) return srZERODIVIDE;
      if (reg[s] == INT_MIN && reg[t] == -1) reg[r] = 0;
      else reg[r] = reg[s] % reg[t];
      break;
    case opCMPI: reg[r] = (reg[s] > reg[t]) - (reg[s] < reg[t]); break;
    case opCMPF: reg[r] = (fReg[s] > fReg[t]) - (fReg[s] < fReg[t]); break;
    case opOUTC: putchar((unsigned char)reg[r]); fflush(stdout); break;
    case opERR: return srDOMAIN;
    default: return srIMEM_ERR;

    case opLDCS:
      handle = store_string(currentinstruction.sarg ? currentinstruction.sarg : "");
      if (handle < 0) return handle == -1 ? srSTRING_LIMIT : srSTRING_MEMORY;
      sReg[r] = handle;
      break;
    case opLDS: sReg[r] = sMem[m]; break;
    case opSTS: sMem[m] = sReg[r]; break;
    case opINS:
      if (ide_mode) fprintf(stderr, "@TM {\"event\":\"input\",\"type\":\"string\",\"opcode\":\"INS\"}\n");
      else printf("Enter value for INS instruction: ");
      fflush(stdout);
      handle = read_string_line(in_Line, STRING_LIMIT);
      if (handle == -1) return srSTRING_LIMIT;
      if (handle <= 0) return srINPUT;
      handle = store_string(in_Line);
      if (handle < 0) return handle == -1 ? srSTRING_LIMIT : srSTRING_MEMORY;
      sReg[r] = handle;
      if (ide_mode) fprintf(stderr, "@TM {\"event\":\"running\"}\n");
      break;
    case opOUTS:
      left = string_value(sReg[r]);
      fputs(left, stdout); fflush(stdout);
      if (ide_mode) {
        fprintf(stderr, "@TM {\"event\":\"output\",\"opcode\":\"OUTS\",\"value\":");
        json_string(stderr, left); fprintf(stderr, "}\n");
      }
      break;
    case opCATS:
      left = string_value(sReg[s]); right = string_value(sReg[t]);
      left_length = strlen(left); right_length = strlen(right);
      if (left_length + right_length > STRING_LIMIT) return srSTRING_LIMIT;
      memcpy(joined, left, left_length);
      memcpy(joined + left_length, right, right_length + 1);
      handle = store_string(joined);
      if (handle < 0) return handle == -1 ? srSTRING_LIMIT : srSTRING_MEMORY;
      sReg[r] = handle;
      break;
    case opCMPS:
      handle = strcmp(string_value(sReg[s]), string_value(sReg[t]));
      reg[r] = (handle > 0) - (handle < 0);
      break;
    /* end of legal instructions */
  } /* case */
  return srOKAY ;
} /* stepTM */

/********************************************/
int doCommand (void)
{ char cmd;
  int stepcnt=0, i;
  unsigned long total_steps = 0;
  int printcnt;
  int stepResult;
  int regNo, loc;
  do
  { printf ("Enter command: ");
    fflush (stdin);
    fflush (stdout);
    if (fgets(in_Line, LINESIZE, stdin) == NULL)
    return FALSE;
    lineLen = strlen(in_Line);
    inCol = 0;
  }
  while (! getWord ());

  cmd = word[0] ;
  switch ( cmd )
  { case 't' :
    /***********************************/
      traceflag = ! traceflag ;
      printf("Tracing now ");
      if ( traceflag ) printf("on.\n"); else printf("off.\n");
      break;

    case 'h' :
    /***********************************/
      printf("Commands are:\n");
      printf("   s(tep <n>      "\
             "Execute n (default 1) TM instructions\n");
      printf("   g(o            "\
             "Execute TM instructions until HALT\n");
      printf("   r(egs          "\
             "Print the contents of the registers\n");
      printf("   i(Mem <b <n>>  "\
             "Print n iMem locations starting at b\n");
      printf("   d(Mem <b <n>>  "\
             "Print n dMem locations starting at b\n");
      printf("   t(race         "\
             "Toggle instruction trace\n");
      printf("   p(rint         "\
             "Toggle print of total instructions executed"\
             " ('go' only)\n");
      printf("   c(lear         "\
             "Reset simulator for new execution of program\n");
      printf("   h(elp          "\
             "Cause this list of commands to be printed\n");
      printf("   q(uit          "\
             "Terminate the simulation\n");
      break;

    case 'p' :
    /***********************************/
      icountflag = ! icountflag ;
      printf("Printing instruction count now ");
      if ( icountflag ) printf("on.\n"); else printf("off.\n");
      break;

    case 's' :
    /***********************************/
      if ( atEOL ())  stepcnt = 1;
      else if ( getNum ())  stepcnt = abs(num);
      else   printf("Step count?\n");
      break;

    case 'g' :   stepcnt = 1 ;     break;

    case 'r' :
    /***********************************/
      for (i = 0; i < NO_REGS; i++)
      { printf("%1d: %4d    ", i,reg[i]);
        if ( (i % 4) == 3 ) printf ("\n");
      }
      break;

    case 'i' :
    /***********************************/
      printcnt = 1 ;
      if ( getNum ())
      { iloc = num ;
        if ( getNum ()) printcnt = num ;
      }
      if ( ! atEOL ())
        printf ("Instruction locations?\n");
      else
      { while ((iloc >= 0) && (iloc < IADDR_SIZE)
                && (printcnt > 0) )
        { writeInstruction(iloc);
          iloc++ ;
          printcnt-- ;
        }
      }
      break;

    case 'd' :
    /***********************************/
      printcnt = 1 ;
      if ( getNum  ())
      { dloc = num ;
        if ( getNum ()) printcnt = num ;
      }
      if ( ! atEOL ())
        printf("Data locations?\n");
      else
      { while ((dloc >= 0) && (dloc < DADDR_SIZE)
                  && (printcnt > 0))
        { printf("%5d: %5d\n",dloc,dMem[dloc]);
          dloc++;
          printcnt--;
        }
      }
      break;

    case 'c' :
    /***********************************/
      iloc = 0;
      dloc = 0;
      stepcnt = 0;
      for (regNo = 0; regNo < NO_REGS; regNo++)
      {
        reg[regNo] = 0;
        fReg[regNo] = 0.0;
      }
      for (loc = 0; loc < DADDR_SIZE; loc++)
      {
        dMem[loc] = 0;
        fMem[loc] = 0.0;
      }

      reset_strings();
  dMem[0] = DADDR_SIZE - 1;
      break;

    case 'q' : return FALSE;  /* break; */

    default : printf("Command %c unknown.\n", cmd); break;
  }  /* case */
  stepResult = srOKAY;
  if ( stepcnt > 0 )
  { if ( cmd == 'g' )
    { stepcnt = 0;
      while (stepResult == srOKAY && total_steps++ < 10000000UL)
      { iloc = reg[PC_REG] ;
        if ( traceflag ) writeInstruction( iloc ) ;
        stepResult = stepTM ();
        stepcnt++;
      }
      if ( icountflag )
        printf("Number of instructions executed = %d\n",stepcnt);
    }
    else
    { while ((stepcnt > 0) && (stepResult == srOKAY))
      { iloc = reg[PC_REG] ;
        if ( traceflag ) writeInstruction( iloc ) ;
        stepResult = stepTM ();
        stepcnt-- ;
      }
    }
    if (total_steps >= 10000000UL && stepResult == srOKAY) stepResult = srLIMIT;
    if (stepResult != srOKAY && stepResult != srHALT) runtime_error = TRUE;
    printf( "%s\n",stepResultTab[stepResult] );
  }
  return TRUE;
} /* doCommand */


/********************************************/
/* E X E C U T I O N   B E G I N S   H E R E */
/********************************************/

int main(int argc, char *argv[])
{
  int batch = argc == 3 && (strcmp(argv[1], "--run") == 0 || strcmp(argv[1], "--ide") == 0);
  const char *name;
  STEPRESULT result = srOKAY;
  unsigned long steps = 0;
  ide_mode = argc == 3 && strcmp(argv[1], "--ide") == 0;
  setvbuf(stdout, NULL, _IONBF, 0);
  setvbuf(stderr, NULL, _IONBF, 0);
  if ((!batch && argc != 2) || (batch && argc != 3)) {
    fprintf(stderr, "usage: %s [--run|--ide] <file.tm>\n", argv[0]); return 1;
  }
  name = argv[batch ? 2 : 1];
  if (strlen(name) >= sizeof(pgmName)-4) { fprintf(stderr,"File path too long\n"); return 1; }
  strcpy(pgmName,name);
  if (!strchr(pgmName,'.')) strcat(pgmName,".tm");
  pgm = fopen(pgmName,"r");
  if (!pgm) { fprintf(stderr,"Cannot open %s\n",pgmName); return 1; }
  if (!readInstructions()) { fclose(pgm); return 1; }
  fclose(pgm);
  if (batch) {
    if (ide_mode) fprintf(stderr, "@TM {\"event\":\"started\"}\n");
    while (result == srOKAY && steps++ < 10000000UL) result = stepTM();
    if (result == srOKAY) result = srLIMIT;
    if (result != srHALT) {
      if (ide_mode) fprintf(stderr, "@TM {\"event\":\"error\",\"message\":\"%s\"}\n", stepResultTab[result]);
      else fprintf(stderr,"TM ERROR: %s\n",stepResultTab[result]);
      return 2;
    }
    return 0;
  }
  printf("TM simulation (enter h for help)...\n");
  while (doCommand()) { }
  printf("Simulation done.\n");
  return runtime_error ? 2 : 0;
}
