/*
   SAS PRXMATCH V1 compatibility probe

   Run this program in a standalone Base SAS session.  It uses only synthetic
   WORK data and the Base SAS DATA step/PROC COPY/PROC EXPORT procedures.

   Output directory:
     Edit the OUTPUT_DIR macro variable below, or leave it at WORK for a
     disposable run.  The directory must already exist (or be creatable by
     the SAS account).  The program writes:

       sas_prxmatch_results.csv
       sas_prxmatch_environment.csv
       sas_prxmatch_fixture.sas7bdat
       sas_prxmatch_fixture.xpt

   The SAS7BDAT and XPT fixture contain the same synthetic source rows.  The
   CSV contains one row per source-row/pattern case, including unsupported
   cases represented as status rows so an invalid pattern cannot abort later
   valid cases.

   This file deliberately does not depend on a project macro library or real
   clinical data.  Run it in the target SAS version/session encoding used for
   the release compatibility decision.
*/

%let output_dir = %sysfunc(pathname(work));
/* Example override: %let output_dir = C:\temp\sas-prxmatch-v1; */

options dlcreatedir mprint symbolgen;
libname prxout "&output_dir";

%let sas_version = %superq(sysver);
%let sas_release = %superq(sysvlong4);
%let sas_encoding = %superq(sysencoding);
%let sas_host = %superq(sysscpl);
%let prx_profile_version = V1;

/* SYSVLONG4 contains the maintenance marker (for example, M8).  Extract it
   without assuming a fixed number of digits in the maintenance level. */
data _null_;
  length release maintenance $96;
  release = symget('sas_release');
  position = prxmatch('/M[0-9]+/', release);
  if position > 0 then maintenance = scan(substr(release, position), 1, 'P');
  else maintenance = 'UNKNOWN';
  call symputx('sas_maintenance', maintenance);
run;

/* Synthetic fixed-width source.  Values are intentionally assigned to
   declared-length variables so the resulting SAS7BDAT/XPT metadata is useful
   for trailing-blank and padding comparisons. */
data work.prxfix;
  length
    source_row_id 8
    fixed_text trailing_text leading_text missing_text empty_text blank_text $12
    ascii_text escaped_text class_text $40
    multibyte_text $80
    numeric_value 8
  ;

  source_row_id = 1;
  fixed_text = 'ABC';
  trailing_text = 'ABC  ';
  leading_text = '  ABC';
  missing_text = ' ';
  empty_text = '';
  blank_text = '     ';
  ascii_text = 'headache-ABC';
  escaped_text = 'a/b a\\b';
  class_text = 'A12';
  /* UTF-8 bytes for two CJK characters followed by ASCII ABC.  Hex literals
     keep this source file ASCII-only so it can submit in a LATIN1 session. */
  multibyte_text = 'E9A0ADE7979B414243'x;
  numeric_value = 123;
  output;

  source_row_id = 2;
  fixed_text = 'XYZ';
  trailing_text = 'XYZ';
  leading_text = 'XYZ';
  missing_text = ' ';
  empty_text = '';
  blank_text = '     ';
  ascii_text = 'migraine';
  escaped_text = 'plain';
  class_text = 'B99';
  multibyte_text = 'E697A5E69CACE8AA9E'x;
  numeric_value = .;
  output;

  source_row_id = 3;
  fixed_text = 'ABC';
  trailing_text = 'ABC       ';
  leading_text = ' ABC';
  missing_text = ' ';
  empty_text = '';
  blank_text = '     ';
  ascii_text = 'Pain';
  escaped_text = 'a/b';
  class_text = 'C07';
  multibyte_text = 'C3A9414243'x;
  numeric_value = 0;
  output;
run;

/* Persist both physical fixture formats from the same synthetic dataset. */
data prxout.sas_prxmatch_fixture;
  set work.prxfix;
run;

libname prxxpt xport "&output_dir./sas_prxmatch_fixture.xpt";
/* XPORT V5 member and variable names are limited to eight characters.  Keep
   the same values while using an explicit portable XPT schema. */
data work.prxxpt;
  set work.prxfix(rename=(
    source_row_id=src_id
    fixed_text=fixedtxt
    trailing_text=trailtxt
    leading_text=leadtxt
    missing_text=misstxt
    empty_text=emptytxt
    blank_text=blanktxt
    ascii_text=asciitxt
    escaped_text=escapetx
    class_text=classtxt
    multibyte_text=multiby
    numeric_value=numval
  ));
run;
proc copy in=work out=prxxpt;
  select prxxpt;
run;
libname prxxpt clear;

data work.prx_sources;
  length
    source_row_id raw_source_row_id 8 variable_name $32 declared_length 8
    source_state $24
    source_value $80
  ;
  set work.prxfix;
  raw_source_row_id = source_row_id;
  /* One source row is expanded into one row per variable so the comparison
     key remains unique without relying on variable_name as a hidden key. */

  variable_name = 'FIXED_TEXT'; source_row_id = raw_source_row_id * 100 + 1;
  declared_length = 12;
  source_value = fixed_text; source_state = 'value'; output;
  variable_name = 'TRAILING_TEXT'; source_row_id = raw_source_row_id * 100 + 2;
  declared_length = 12;
  source_value = trailing_text; source_state = 'trailing_blanks'; output;
  variable_name = 'LEADING_TEXT'; source_row_id = raw_source_row_id * 100 + 3;
  declared_length = 12;
  source_value = leading_text; source_state = 'leading_blanks'; output;
  variable_name = 'MISSING_TEXT'; source_row_id = raw_source_row_id * 100 + 4;
  declared_length = 12;
  source_value = missing_text; source_state = 'character_missing'; output;
  variable_name = 'EMPTY_TEXT'; source_row_id = raw_source_row_id * 100 + 5;
  declared_length = 12;
  source_value = empty_text; source_state = 'empty_string'; output;
  variable_name = 'BLANK_TEXT'; source_row_id = raw_source_row_id * 100 + 6;
  declared_length = 12;
  source_value = blank_text; source_state = 'blank_only'; output;
  variable_name = 'ASCII_TEXT'; source_row_id = raw_source_row_id * 100 + 7;
  declared_length = 40;
  source_value = ascii_text; source_state = 'value'; output;
  variable_name = 'ESCAPED_TEXT'; source_row_id = raw_source_row_id * 100 + 8;
  declared_length = 40;
  source_value = escaped_text; source_state = 'value'; output;
  variable_name = 'CLASS_TEXT'; source_row_id = raw_source_row_id * 100 + 9;
  declared_length = 40;
  source_value = class_text; source_state = 'value'; output;
  variable_name = 'MULTIBYTE_TEXT'; source_row_id = raw_source_row_id * 100 + 10;
  declared_length = 80;
  source_value = multibyte_text; source_state = 'multibyte'; output;
run;

data work.prx_valid_patterns;
  length case_id $48 pattern_literal $160 pattern_body $120 modifiers $8;
  infile datalines dlm='~' dsd truncover;
  input case_id :$48. pattern_literal :$160. pattern_body :$120. modifiers :$8.;
  datalines;
literal~/ABC/~ABC~
anchor_start~/^ABC/~^ABC~
anchor_end~/ABC$/~ABC$~
alternation~/headache|migraine/~headache|migraine~
class~/^[A-Z][0-9]{2}$/~^[A-Z][0-9]{2}$~
quantifier~/A{2,3}/~A{2,3}~
dot~/A.C/~A.C~
case_insensitive~/headache/i~headache~i
multiline~/^ABC$/m~^ABC$~m
dotall~/A.B/s~A.B~s
delimiter_escape~/a\/b/~a\/b~
backslash_escape~/a\\b/~a\\b~
whitespace~/\\s{2,}/~\\s{2,}~
word_boundary~/\\bABC\\b/~\\bABC\\b~
no_match~/ZZZZ/~ZZZZ~
;
run;

data work.prx_unsupported_patterns;
  length case_id $48 pattern_literal $160 pattern_body $120 modifiers $8
    error_class $48 error_message $160;
  /* Use explicit assignments so semicolons in the probe value cannot be
     interpreted as DATA step input delimiters or shift later CSV columns. */
  case_id = 'dynamic_pattern';
  pattern_literal = '<dynamic>';
  pattern_body = '<dynamic>';
  modifiers = '';
  error_class = 'dynamic_pattern';
  error_message = 'V1 requires a literal PRX pattern';
  output;

  case_id = 'unicode_property';
  pattern_literal = '/\p{L}/';
  pattern_body = '\p{L}';
  modifiers = '';
  error_class = 'unsupported_construct';
  error_message = 'V1 profile has no verified Unicode property mapping';
  output;

  case_id = 'perl_code';
  pattern_literal = '/(?{1})/';
  pattern_body = '(?{1})';
  modifiers = '';
  error_class = 'unsupported_construct';
  error_message = 'Perl code execution is not accepted';
  output;

  case_id = 'multiple_statement';
  pattern_literal = '/ABC/; data x;';
  pattern_body = '/ABC/; data x;';
  modifiers = '';
  error_class = 'multiple_statement';
  error_message = 'Only one PRXMATCH expression is accepted';
  output;
run;

/* Valid cases are evaluated only after all source/pattern rows exist.  A
   PROC SQL cross join keeps the case matrix explicit and avoids relying on
   POINT= iteration details that vary between SAS releases. */
proc sql;
  create table work.prx_valid_cases as
  select s.*, p.case_id, p.pattern_literal, p.pattern_body, p.modifiers
  from work.prx_sources as s, work.prx_valid_patterns as p;
quit;

data work.prx_valid_results;
  length
    case_id $48 source_state $24 pattern_literal $160 pattern_body $120
    modifiers $8 variable_name $32 source_value_hex $160
    status $24 error_class $48 error_message $160
    match_boolean not_re_boolean 8
    prx_position 8
    source_value_byte_length source_value_character_length 8
  ;
  set work.prx_valid_cases;
  prx_position = prxmatch(pattern_literal, source_value);
  match_boolean = (prx_position > 0);
  not_re_boolean = (prx_position = 0);
  status = 'valid'; error_class = ''; error_message = '';
  source_value_hex = put(source_value, $hex160.);
  source_value_byte_length = lengthc(source_value);
  source_value_character_length = lengthc(source_value);
  output;
run;

/* Unsupported cases are explicit result rows and do not execute invalid PRX. */
proc sql;
  create table work.prx_unsupported_cases as
  select s.*, p.case_id, p.pattern_literal, p.pattern_body, p.modifiers,
    p.error_class, p.error_message
  from work.prx_sources as s, work.prx_unsupported_patterns as p;
quit;

data work.prx_unsupported_results;
  length
    source_row_id 8 source_state $24 variable_name $32 declared_length 8
    source_value $80 source_value_hex $160
    case_id $48 pattern_literal $160 pattern_body $120 modifiers $8
    status $24 error_class $48 error_message $160
    prx_position match_boolean not_re_boolean 8
    source_value_byte_length source_value_character_length 8
  ;
  set work.prx_unsupported_cases;
  status = 'unsupported';
  source_value_hex = put(source_value, $hex160.);
  source_value_byte_length = lengthc(source_value);
  source_value_character_length = lengthc(source_value);
  prx_position = .; match_boolean = .; not_re_boolean = .;
  output;
run;

data work.prx_results;
  length profile_version $8
    sas_version sas_release sas_maintenance session_encoding host $96;
  set work.prx_valid_results work.prx_unsupported_results;
  profile_version = "&prx_profile_version";
  sas_version = "&sas_version";
  sas_release = "&sas_release";
  sas_maintenance = "&sas_maintenance";
  session_encoding = "&sas_encoding";
  host = "&sas_host";
run;

proc export data=work.prx_results
  outfile="&output_dir./sas_prxmatch_results.csv"
  dbms=csv replace;
  putnames=yes;
run;

data work.prx_environment;
  length sas_version sas_release sas_maintenance session_encoding host
    output_dir $256;
  sas_version = "&sas_version";
  sas_release = "&sas_release";
  sas_maintenance = "&sas_maintenance";
  session_encoding = "&sas_encoding";
  host = "&sas_host";
  output_dir = "&output_dir";
run;

proc export data=work.prx_environment
  outfile="&output_dir./sas_prxmatch_environment.csv"
  dbms=csv replace;
  putnames=yes;
run;

libname prxout clear;

%put NOTE: SAS PRXMATCH V1 validation outputs are in &output_dir.;
