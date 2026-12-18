/*
   SAS WHERE Character Functions V1 differential fixture

   Run this program in the target Base SAS session.  Override OUTPUT_DIR when
   required, for example:

     %let output_dir=C:\temp\sas-where-functions-v1;

   The program writes:
     sas_where_function_results.csv
     sas_where_function_environment.csv
     sas_where_function_fixture.sas7bdat
     sas_where_function_fixture.xpt

   This is a validation fixture, not production Viewer code.  The Viewer
   comparator must compare the stable (case_id, source_row_id) keys and the
   returned value/type columns independently.  The XPORT V5 format limits
   variable names to eight characters, so its copy uses ROW_ID for the
   source-row key; the SAS7BDAT copy keeps SOURCE_ROW_ID.
*/

%let output_dir=%sysfunc(pathname(work));

options mprint mlogic symbolgen validvarname=any;

%macro ensure_output_dir;
  %if not %sysfunc(fileexist("&output_dir")) %then %do;
    %put ERROR: OUTPUT_DIR does not exist: &output_dir;
    %return;
  %end;
%mend;
%ensure_output_dir

libname sasout "&output_dir";

/* Fixed-width character values, explicit empty/blank values, delimiters and
   a quoted delimiter case.  LENGTHC records the declared SAS character width;
   source_lengthn records the non-blank length without using LENGTHB. */
data work.sas_where_function_fixture;
  length source_row_id 8 text value $80;

  source_row_id=1; text='  PAIN  '; value='a1 2b'; output;
  source_row_id=2; text='A-B-C'; value='123-ABC'; output;
  source_row_id=3; text='A--C'; value='12 34'; output;
  source_row_id=4; text='-A-B-'; value='ABC-123'; output;
  source_row_id=5; call missing(text, value); output;
  source_row_id=6; text='   '; value=''; output;
  source_row_id=7; text='A-"B-C"-D'; value='AbC'; output;
  source_row_id=8; text='start'; value='AABB'; output;
run;

data sasout.sas_where_function_fixture;
  set work.sas_where_function_fixture;
run;

libname xpt xport "&output_dir./sas_where_function_fixture.xpt";
data xpt.fixture;
  set work.sas_where_function_fixture (rename=(source_row_id=row_id));
run;
libname xpt clear;

/* Emit one result row per function/case/source row.  Character and numeric
   result columns remain separate so missing and type mismatches are visible. */
data work.sas_where_function_results;
  set work.sas_where_function_fixture;
  length case_id $48 function_name $12 expression $200
         result_character $200 result_character_hex $400 result_numeric 8
         result_kind $10 source_hex $160;
  source_lengthc=lengthc(text);
  source_lengthn=lengthn(text);
  source_missing=missing(text);
  source_hex=put(text,$hex160.);

  /* STRIP */
  call missing(result_character, result_character_hex, result_numeric);
  case_id='strip_source'; function_name='STRIP'; expression='STRIP(TEXT)';
  result_kind='character'; result_character=strip(text);
  result_character_hex=put(result_character,$hex400.); output;

  /* SUBSTR: positive, one-based read-only WHERE expressions */
  call missing(result_character, result_character_hex, result_numeric);
  case_id='substr_first_three'; function_name='SUBSTR';
  expression='SUBSTR(TEXT,1,3)'; result_kind='character';
  result_character=substr(text,1,3);
  result_character_hex=put(result_character,$hex400.); output;

  call missing(result_character, result_character_hex, result_numeric);
  case_id='substr_from_second'; function_name='SUBSTR';
  expression='SUBSTR(TEXT,2)'; result_kind='character';
  result_character=substr(text,2);
  result_character_hex=put(result_character,$hex400.); output;

  /* SCAN / COUNTW explicit delimiter and negative word index */
  call missing(result_character, result_character_hex, result_numeric);
  case_id='scan_first_dash'; function_name='SCAN';
  expression="SCAN(TEXT,1,'-')"; result_kind='character';
  result_character=scan(text,1,'-');
  result_character_hex=put(result_character,$hex400.); output;

  call missing(result_character, result_character_hex, result_numeric);
  case_id='scan_last_dash'; function_name='SCAN';
  expression="SCAN(TEXT,-1,'-')"; result_kind='character';
  result_character=scan(text,-1,'-');
  result_character_hex=put(result_character,$hex400.); output;

  call missing(result_character, result_character_hex, result_numeric);
  case_id='scan_quoted_delimiter'; function_name='SCAN';
  expression="SCAN(TEXT,1,,'q')"; result_kind='character';
  result_character=scan(text,1,,'q');
  result_character_hex=put(result_character,$hex400.); output;

  call missing(result_character, result_character_hex, result_numeric);
  case_id='countw_dash'; function_name='COUNTW';
  expression="COUNTW(TEXT,'-')"; result_kind='numeric';
  result_numeric=countw(text,'-'); output;

  call missing(result_character, result_character_hex, result_numeric);
  case_id='countw_multiple'; function_name='COUNTW';
  expression="COUNTW(TEXT,'-','m')"; result_kind='numeric';
  result_numeric=countw(text,'-','m'); output;

  /* COMPRESS, including the omitted charlist contract. */
  call missing(result_character, result_character_hex, result_numeric);
  case_id='compress_blanks'; function_name='COMPRESS';
  expression='COMPRESS(VALUE)'; result_kind='character';
  result_character=compress(value);
  result_character_hex=put(result_character,$hex400.); output;

  call missing(result_character, result_character_hex, result_numeric);
  case_id='compress_dash'; function_name='COMPRESS';
  expression="COMPRESS(VALUE,'-')"; result_kind='character';
  result_character=compress(value,'-');
  result_character_hex=put(result_character,$hex400.); output;

  call missing(result_character, result_character_hex, result_numeric);
  case_id='compress_keep_digits'; function_name='COMPRESS';
  expression="COMPRESS(VALUE,,'kd')"; result_kind='character';
  result_character=compress(value,,'kd');
  result_character_hex=put(result_character,$hex400.); output;

  call missing(result_character, result_character_hex, result_numeric);
  case_id='compress_keep_alpha'; function_name='COMPRESS';
  expression="COMPRESS(VALUE,,'ka')"; result_kind='character';
  result_character=compress(value,,'ka');
  result_character_hex=put(result_character,$hex400.); output;

  keep case_id function_name expression result_kind result_character result_character_hex result_numeric
        source_row_id source_lengthc source_lengthn source_missing source_hex;
run;

proc export data=work.sas_where_function_results
  outfile="&output_dir./sas_where_function_results.csv"
  dbms=csv replace;
run;

data work.sas_where_function_environment;
  length sas_version $64 maintenance_level $32 session_encoding $64;
  sas_version=symget('sysvlong');
  maintenance_level=symget('sysvlong4');
  session_encoding=symget('sysencoding');
run;

proc export data=work.sas_where_function_environment
  outfile="&output_dir./sas_where_function_environment.csv"
  dbms=csv replace;
run;

%put NOTE: SAS WHERE function fixture written to &output_dir;
