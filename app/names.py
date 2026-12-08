"""A best guess at whether an author's first name is usually a man's or a
woman's, to pick a matching voice. Names used for both (Alex, Sam, Jordan...)
are left out on purpose, so those authors get any voice. A hand-made list of
common names; add to it freely."""

MALE = set("""
aaron abdul abraham adam adrian ahmed aidan alan alastair albert alberto alec alejandro alexander
alexandre alfred ali alistair amir anders andre andreas andrew andy angus anthony anton antonio
archie arjun arnold arthur ashok barry basil ben benedict benjamin bernard bill billy bob boris
brad bradley brendan brett brian bruce bryan callum calvin cameron carl carlos cecil charles
charlie chris christian christoph christopher clive colin conor craig curtis cyril dale damian
damien dan daniel danny darren dave david dean declan dennis derek desmond dev diego dimitri
dominic don donald douglas duncan dylan eamonn ed eddie edgar edmund eduardo edward edwin eli
elijah elliot elliott emmanuel enrique eric erik ernest ethan eugene evan ewan fabio felix
fergus fernando finn francesco francis francisco frank frankie fraser fred freddie frederick
gabriel gareth garry gary gavin geoff geoffrey george georg gerald gerard gerry gilbert giovanni
glen glenn gordon graeme graham grant greg gregory guillaume gus guy hamish hans harold harry
harvey hassan hector henry herbert howard hugh hugo iain ian ibrahim igor imran isaac ivan jack
jacob jacques jake james jamie jan jared jason javier jay jeff jeffrey jeremy jerome jerry jim
jimmy joe joel johan johannes john johnny jon jonathan jonny jorge jose josef joseph josh joshua
juan julian julius justin kai karl keith ken kenneth kevin kieran kirk klaus kurt lance larry
laurence lawrence lee leo leon leonard leslie lewis liam lionel lorenzo louis luca lucas luis
luke malcolm marc marco marcus mario mark martin marvin mateo matt matthew matthias max maxwell
michael michel miguel mike miles mitchell mohamed mohammed muhammad murray nathan nathaniel neil
nicholas nick nigel noah norman oliver ollie omar oscar owen pablo patrick paul pedro peter
phil philip phillip pierre piers rafael rahul raj ralph ramon randy ravi ray raymond reginald
rhys ricardo richard rick ricky rob robbie robert roberto rod roger roland ron ronald rory ross
roy rupert russell ryan salvatore samuel sanjay scott sean sebastian sergei sergio seth shane
shaun sid sidney simon sol stanley stefan stephen steve steven stewart stuart sunil tariq ted
terence terry theo theodore thomas tim timothy toby todd tom tommy tony travis trevor tristan
troy umar vernon victor vikram vincent vivek walter warren wayne wesley will william xavier
yusuf zach zachary
""".split())

FEMALE = set("""
abigail ada adele adriana agnes aisha alice alicia alison amanda amber amelia amy ana anastasia
andrea angela angelica angie anita ann anna anne annette annie antonia anya april arabella
audrey aurora barbara beatrice becky belinda bella beth bethany betty beverley beverly bianca
bonnie brenda bridget brittany caitlin camilla candice cara carla carmen carol caroline carolyn
cassandra catherine cathy cecilia celia charlotte chelsea cheryl chloe christina christine
cindy claire clara clare claudia colette constance cora courtney cynthia daisy dana daniela
danielle daphne dawn deborah debbie debra deirdre delia denise diana diane dolores donna dora
doris dorothy edith eileen elaine eleanor elena eliza elizabeth ella ellen ellie eloise elsa
emily emma erica erin esther eva eve evelyn fatima felicity fiona flora florence frances
francesca freya gabriela gabrielle gail gemma georgia georgina geraldine gillian gina ginny
gloria grace greta gwen gwendolyn hannah harriet hayley hazel heather heidi helen helena hilary
holly imogen ines ingrid irene iris isabel isabella isabelle ivy jacqueline jade jan jane janet
janice jasmine jean jeanette jemima jenna jennifer jenny jess jessica jill jo joan joanna joanne
jocelyn josephine joy joyce judith judy julia julie juliet june karen kate katherine kathleen
kathryn kathy katie katrina kay kayla kelly kerry kim kimberly kirsty kristen kristin laila
laura lauren leah leila lena lesley lila lilian lillian lily linda lisa liz lizzie lois lola
lorna lorraine louisa louise lucia lucy lydia lynn lynne madeleine madeline maggie maisie mandy
margaret margot maria mariana marian marianne marie marilyn marina marion marjorie marnie martha
mary matilda maureen maxine maya megan melanie melissa meredith mia michelle mildred millie
miranda miriam molly monica monique nadia nancy naomi natalie natasha nell nicola nicole nina
nora norah olga olive olivia paige pamela patricia paula pauline penelope penny philippa phoebe
pippa polly priscilla priya rachel rebecca regina rita roberta rosa rosalind rose rosemary
rosie roxanne ruby ruth sabrina sally samantha sandra sara sarah sasha selina serena sharon
sheila shirley siobhan sofia sonia sophia sophie stella stephanie susan susanna susie suzanne
sylvia tamara tanya tara teresa tessa theresa tina tracey tracy ursula valerie vanessa vera
veronica victoria violet virginia wendy yasmin yvonne zara zoe
""".split())

FEMALE.discard("jan")  # Jan is a man's name in much of Europe
